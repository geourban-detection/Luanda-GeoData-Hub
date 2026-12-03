from __future__ import annotations

import os
from pathlib import Path
from secrets import token_hex

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app.security.crypto import KeyRing

_MAGIC = b"LGHBAK01"
_NONCE_LENGTH = 12
_TAG_LENGTH = 16
_CHUNK_SIZE = 1024 * 1024


class EncryptedBackupWriter:
    def __init__(self, destination: Path, keyring: KeyRing):
        destination.parent.mkdir(parents=True, exist_ok=True)
        version = keyring.active_version.encode("ascii")
        if len(version) > 255:
            raise ValueError("Encryption key version is too long")
        nonce = os.urandom(_NONCE_LENGTH)
        self._header = _MAGIC + bytes((len(version),)) + version + nonce
        self._encryptor = Cipher(
            algorithms.AES(keyring.encryption_keys[keyring.active_version]),
            modes.GCM(nonce),
        ).encryptor()
        self._encryptor.authenticate_additional_data(self._header)
        self._destination = destination
        self._temporary = destination.with_name(f".{destination.name}.{token_hex(8)}.part")
        descriptor = os.open(
            self._temporary,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        self._stream = os.fdopen(descriptor, "wb")
        self._stream.write(self._header)
        self._finished = False

    def write(self, data: bytes) -> int:
        if self._finished:
            raise ValueError("Encrypted backup stream is already finalized")
        self._stream.write(self._encryptor.update(data))
        return len(data)

    def flush(self) -> None:
        self._stream.flush()

    def finish(self) -> None:
        if self._finished:
            return
        self._stream.write(self._encryptor.finalize())
        self._stream.write(self._encryptor.tag)
        self._stream.flush()
        os.fsync(self._stream.fileno())
        self._stream.close()
        try:
            os.link(self._temporary, self._destination)
        finally:
            self._temporary.unlink(missing_ok=True)
            self._finished = True

    def abort(self) -> None:
        if not self._stream.closed:
            self._stream.close()
        self._temporary.unlink(missing_ok=True)
        self._finished = True

    def __enter__(self) -> EncryptedBackupWriter:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> None:
        if exc_type is None:
            self.finish()
        else:
            self.abort()


def encrypt_backup(source: Path, destination: Path, keyring: KeyRing) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"Backup source is not a file: {source}")
    with (
        source.open("rb") as input_stream,
        EncryptedBackupWriter(
            destination,
            keyring,
        ) as output_stream,
    ):
        for block in iter(lambda: input_stream.read(_CHUNK_SIZE), b""):
            output_stream.write(block)


def decrypt_backup(source: Path, destination: Path, keyring: KeyRing) -> None:
    if destination.exists():
        raise FileExistsError(f"Restore destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{token_hex(8)}.part")
    try:
        with source.open("rb") as input_stream:
            magic = input_stream.read(len(_MAGIC))
            version_length = input_stream.read(1)
            if magic != _MAGIC or len(version_length) != 1:
                raise ValueError("Invalid encrypted backup header")
            version_size = version_length[0]
            version_bytes = input_stream.read(version_size)
            nonce = input_stream.read(_NONCE_LENGTH)
            if not version_bytes or len(nonce) != _NONCE_LENGTH:
                raise ValueError("Invalid encrypted backup header")
            try:
                version = version_bytes.decode("ascii")
                key = keyring.encryption_keys[version]
            except (UnicodeDecodeError, KeyError) as exc:
                raise ValueError("Encrypted backup requires an unavailable key version") from exc
            header = magic + version_length + version_bytes + nonce
            file_size = source.stat().st_size
            ciphertext_size = file_size - len(header) - _TAG_LENGTH
            if ciphertext_size < 0:
                raise ValueError("Encrypted backup is truncated")
            input_stream.seek(file_size - _TAG_LENGTH)
            tag = input_stream.read(_TAG_LENGTH)
            if len(tag) != _TAG_LENGTH:
                raise ValueError("Encrypted backup is truncated")
            input_stream.seek(len(header))
            decryptor = Cipher(
                algorithms.AES(key),
                modes.GCM(nonce, tag),
            ).decryptor()
            decryptor.authenticate_additional_data(header)
            descriptor = os.open(
                temporary,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            with os.fdopen(descriptor, "wb") as output_stream:
                remaining = ciphertext_size
                while remaining:
                    block = input_stream.read(min(_CHUNK_SIZE, remaining))
                    if not block:
                        raise ValueError("Encrypted backup is truncated")
                    remaining -= len(block)
                    output_stream.write(decryptor.update(block))
                try:
                    output_stream.write(decryptor.finalize())
                except InvalidTag as exc:
                    raise ValueError("Encrypted backup authentication failed") from exc
                output_stream.flush()
                os.fsync(output_stream.fileno())
        os.link(temporary, destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    temporary.unlink(missing_ok=True)
