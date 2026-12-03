from __future__ import annotations

import json

import pytest

from app.security.crypto import (
    FieldCipher,
    KeyRing,
    decrypt_keyring_backup,
    encrypt_keyring_backup,
    load_keyring,
    write_keyring,
)


def test_field_cipher_authenticates_context_and_ciphertext() -> None:
    cipher = FieldCipher(KeyRing.generate())
    encrypted = cipher.encrypt("user@example.test", "auth_users.email")

    assert cipher.decrypt(encrypted, "auth_users.email") == "user@example.test"
    with pytest.raises(ValueError, match="integrity verification"):
        cipher.decrypt(encrypted, "auth_users.name")

    version, encoded = encrypted.split(":", maxsplit=1)
    changed = encoded[:-2] + ("AA" if encoded[-2:] != "AA" else "BB")
    with pytest.raises(ValueError, match="integrity verification"):
        cipher.decrypt(f"{version}:{changed}", "auth_users.email")


def test_key_rotation_keeps_old_ciphertexts_readable_and_index_stable() -> None:
    original = KeyRing.generate()
    cipher = FieldCipher(original)
    encrypted = cipher.encrypt("Full Name", "auth_users.name")
    email_index = cipher.email_index("USER@example.test")
    rotated = FieldCipher(original.with_rotated_key())

    assert rotated.decrypt(encrypted, "auth_users.name") == "Full Name"
    assert rotated.encrypt("new value", "auth_users.name").startswith("v2:")
    assert rotated.email_index("user@example.test") == email_index


def test_keyring_file_requires_private_permissions_and_roundtrips(tmp_path) -> None:
    path = tmp_path / "keyring.json"
    keyring = KeyRing.generate()
    write_keyring(path, keyring)

    assert load_keyring(path) == keyring
    if path.stat().st_mode & 0o077:
        pytest.fail("Keyring permissions were not restricted")

    document = json.loads(path.read_text())
    document["format"] = 99
    path.write_text(json.dumps(document))
    path.chmod(0o600)
    with pytest.raises(ValueError, match="format"):
        load_keyring(path)


def test_keyring_backup_is_encrypted_and_rejects_wrong_passphrase() -> None:
    keyring = KeyRing.generate()
    encrypted = encrypt_keyring_backup(keyring, "an adequately long passphrase")

    assert keyring.to_json().encode() not in encrypted
    assert (
        decrypt_keyring_backup(
            encrypted,
            "an adequately long passphrase",
        )
        == keyring
    )
    with pytest.raises(ValueError, match="authentication failed"):
        decrypt_keyring_backup(encrypted, "a different long passphrase")
