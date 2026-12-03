from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from app.auth.repository import create_auth_repository
from app.core.config import get_settings
from app.security.crypto import (
    KeyRing,
    decrypt_keyring_backup,
    encrypt_keyring_backup,
    load_keyring,
    write_keyring,
)


def _confirmed_passphrase() -> str:
    passphrase = getpass.getpass("Key backup passphrase (minimum 16 characters): ")
    confirmation = getpass.getpass("Confirm key backup passphrase: ")
    if passphrase != confirmation:
        raise ValueError("Passphrases do not match")
    if len(passphrase) < 16:
        raise ValueError("Key backup passphrase must contain at least 16 characters")
    return passphrase


def main() -> None:
    settings = get_settings()
    keyring_path = settings.field_encryption_key_file
    parser = argparse.ArgumentParser(description="Manage local encryption keys")
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("initialize")
    subparsers.add_parser("rotate")
    backup_parser = subparsers.add_parser("backup-keyring")
    backup_parser.add_argument("--output", type=Path, required=True)
    restore_parser = subparsers.add_parser("restore-keyring")
    restore_parser.add_argument("--input", type=Path, required=True)
    restore_parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()

    try:
        if args.command == "initialize":
            if keyring_path.exists():
                raise ValueError(f"Keyring already exists: {keyring_path}")
            write_keyring(keyring_path, KeyRing.generate())
            print(f"Created encryption keyring: {keyring_path}")
        elif args.command == "rotate":
            if not keyring_path.is_file():
                raise ValueError("Initialize an encryption keyring before rotating keys")
            rotated = load_keyring(keyring_path).with_rotated_key()
            write_keyring(keyring_path, rotated)
            repository = create_auth_repository(settings)
            try:
                updated = repository.reencrypt_user_profiles()
            finally:
                repository.close()
            print(
                f"Activated {rotated.active_version}; re-encrypted {updated} "
                "user profile(s). Retain prior keys until backups expire."
            )
        elif args.command == "backup-keyring":
            keyring = load_keyring(keyring_path)
            payload = encrypt_keyring_backup(keyring, _confirmed_passphrase())
            args.output.parent.mkdir(parents=True, exist_ok=True)
            descriptor = os.open(
                args.output,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            print(f"Encrypted keyring backup written to {args.output}")
        else:
            if keyring_path.exists() and not args.replace:
                raise ValueError(
                    "Keyring already exists; use --replace only after verifying the recovery file"
                )
            passphrase = getpass.getpass("Key backup passphrase: ")
            keyring = decrypt_keyring_backup(args.input.read_bytes(), passphrase)
            write_keyring(keyring_path, keyring)
            print(f"Restored encryption keyring: {keyring_path}")
    except (OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
