from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from secrets import token_bytes

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

_KEY_VERSION = re.compile(r"^v[1-9][0-9]*$")
_KEY_SIZE = 32
_KEY_BACKUP_MAGIC = b"LGHKEY01"


def _decode_key(value: str, label: str) -> bytes:
    try:
        key = base64.b64decode(value, validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"{label} must be valid base64") from exc
    if len(key) != _KEY_SIZE:
        raise ValueError(f"{label} must contain exactly 32 bytes")
    return key


@dataclass(frozen=True)
class KeyRing:
    active_version: str
    encryption_keys: dict[str, bytes]
    email_index_key: bytes

    def __post_init__(self) -> None:
        if self.active_version not in self.encryption_keys:
            raise ValueError("Active encryption key is missing from the keyring")
        if any(not _KEY_VERSION.fullmatch(version) for version in self.encryption_keys):
            raise ValueError("Encryption key versions must use the vN format")
        if any(len(key) != _KEY_SIZE for key in self.encryption_keys.values()):
            raise ValueError("Every encryption key must contain exactly 32 bytes")
        if len(self.email_index_key) != _KEY_SIZE:
            raise ValueError("Email index key must contain exactly 32 bytes")

    @classmethod
    def from_json(cls, payload: str) -> KeyRing:
        try:
            document = json.loads(payload)
            if document.get("format") != 1:
                raise ValueError("Unsupported encryption keyring format")
            keys = {
                version: _decode_key(value, f"Encryption key {version}")
                for version, value in document["encryption_keys"].items()
            }
            return cls(
                active_version=document["active_version"],
                encryption_keys=keys,
                email_index_key=_decode_key(
                    document["email_index_key"],
                    "Email index key",
                ),
            )
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Encryption keyring has an invalid structure") from exc

    def to_json(self) -> str:
        document = {
            "format": 1,
            "active_version": self.active_version,
            "encryption_keys": {
                version: base64.b64encode(key).decode("ascii")
                for version, key in sorted(self.encryption_keys.items())
            },
            "email_index_key": base64.b64encode(self.email_index_key).decode("ascii"),
        }
        return json.dumps(document, sort_keys=True, indent=2) + "\n"

    @classmethod
    def generate(cls) -> KeyRing:
        return cls(
            active_version="v1",
            encryption_keys={"v1": token_bytes(_KEY_SIZE)},
            email_index_key=token_bytes(_KEY_SIZE),
        )

    def with_rotated_key(self) -> KeyRing:
        versions = [int(version[1:]) for version in self.encryption_keys]
        version = f"v{max(versions, default=0) + 1}"
        return KeyRing(
            active_version=version,
            encryption_keys={**self.encryption_keys, version: token_bytes(_KEY_SIZE)},
            email_index_key=self.email_index_key,
        )


def load_keyring(path: Path) -> KeyRing:
    try:
        file_stat = path.stat()
    except OSError as exc:
        raise ValueError(f"Encryption keyring is unavailable: {path}") from exc
    if os.name == "posix" and stat.S_IMODE(file_stat.st_mode) & 0o077:
        raise ValueError("Encryption keyring permissions must be restricted to its owner")
    return KeyRing.from_json(path.read_text(encoding="utf-8"))


def write_keyring(path: Path, keyring: KeyRing) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        path.parent.chmod(0o700)
    temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(temporary, flags, 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(keyring.to_json())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    if os.name == "posix":
        path.chmod(0o600)


def encrypt_keyring_backup(keyring: KeyRing, passphrase: str) -> bytes:
    if len(passphrase) < 16:
        raise ValueError("Keyring backup passphrase must contain at least 16 characters")
    salt = token_bytes(16)
    nonce = token_bytes(12)
    header = _KEY_BACKUP_MAGIC + salt + nonce
    key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode("utf-8"))
    return header + AESGCM(key).encrypt(
        nonce,
        keyring.to_json().encode("utf-8"),
        header,
    )


def decrypt_keyring_backup(payload: bytes, passphrase: str) -> KeyRing:
    header_size = len(_KEY_BACKUP_MAGIC) + 16 + 12
    if len(payload) < header_size + 16 or not payload.startswith(_KEY_BACKUP_MAGIC):
        raise ValueError("Invalid encrypted keyring backup")
    header = payload[:header_size]
    salt = header[len(_KEY_BACKUP_MAGIC) : len(_KEY_BACKUP_MAGIC) + 16]
    nonce = header[-12:]
    key = Scrypt(salt=salt, length=32, n=2**15, r=8, p=1).derive(passphrase.encode("utf-8"))
    try:
        plaintext = AESGCM(key).decrypt(nonce, payload[header_size:], header)
    except InvalidTag as exc:
        raise ValueError("Keyring backup authentication failed") from exc
    return KeyRing.from_json(plaintext.decode("utf-8"))


class FieldCipher:
    def __init__(self, keyring: KeyRing):
        self._keyring = keyring

    @classmethod
    def from_file(cls, path: Path) -> FieldCipher:
        return cls(load_keyring(path))

    @property
    def active_version(self) -> str:
        return self._keyring.active_version

    def encrypt(self, value: str, context: str) -> str:
        version = self._keyring.active_version
        nonce = token_bytes(12)
        aad = f"luanda-geodata:{context}:{version}".encode()
        ciphertext = AESGCM(self._keyring.encryption_keys[version]).encrypt(
            nonce,
            value.encode("utf-8"),
            aad,
        )
        encoded = base64.urlsafe_b64encode(nonce + ciphertext).decode("ascii")
        return f"{version}:{encoded}"

    def decrypt(self, value: str, context: str) -> str:
        try:
            version, encoded = value.split(":", maxsplit=1)
            key = self._keyring.encryption_keys[version]
            payload = base64.b64decode(encoded, altchars=b"-_", validate=True)
            nonce, ciphertext = payload[:12], payload[12:]
            if len(nonce) != 12 or len(ciphertext) < 16:
                raise ValueError
            aad = f"luanda-geodata:{context}:{version}".encode()
            return AESGCM(key).decrypt(nonce, ciphertext, aad).decode("utf-8")
        except (KeyError, ValueError, UnicodeDecodeError, InvalidTag) as exc:
            raise ValueError("Encrypted field failed integrity verification") from exc

    def email_index(self, email: str) -> str:
        normalized = email.strip().casefold().encode("utf-8")
        return hmac.new(
            self._keyring.email_index_key,
            normalized,
            hashlib.sha256,
        ).hexdigest()

    def reencrypt(self, value: str, context: str) -> str:
        if value.split(":", maxsplit=1)[0] == self.active_version:
            return value
        return self.encrypt(self.decrypt(value, context), context)
