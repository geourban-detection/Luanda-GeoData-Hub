from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import get_settings  # noqa: E402
from app.security.backups import (  # noqa: E402
    EncryptedBackupWriter,
    decrypt_backup,
)
from app.security.crypto import KeyRing, load_keyring  # noqa: E402

_CHUNK_SIZE = 1024 * 1024


class _HashingReader:
    def __init__(self, stream: BinaryIO):
        self._stream = stream
        self.digest = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        block = self._stream.read(size)
        self.digest.update(block)
        return block


def _snapshot_sqlite(source: Path, destination: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(f"SQLite catalog not found: {source}")
    descriptor = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(descriptor)
    with sqlite3.connect(f"file:{source.resolve()}?mode=ro", uri=True) as input_db:
        with sqlite3.connect(destination) as output_db:
            input_db.backup(output_db)
    with sqlite3.connect(f"file:{destination.resolve()}?mode=ro", uri=True) as snapshot:
        integrity = snapshot.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise RuntimeError(f"SQLite snapshot integrity check failed: {integrity}")


def _pg_dump(database_url: str, destination: Path) -> None:
    executable = shutil.which("pg_dump")
    if executable is None:
        raise RuntimeError("pg_dump is required to back up a PostgreSQL catalog")
    url = make_url(database_url)
    if not url.drivername.startswith("postgresql"):
        raise ValueError("Database backup URL must use PostgreSQL")
    password_file = destination.with_name(f".pgpass-{uuid4().hex}")
    environment = os.environ.copy()
    if url.password is not None:
        host = url.host or "localhost"
        port = str(url.port or 5432)
        database = url.database or "*"
        username = url.username or "*"
        password = url.password
        escaped_password = password.replace("\\", "\\\\").replace(":", "\\:")
        escaped_user = username.replace("\\", "\\\\").replace(":", "\\:")
        escaped_database = database.replace("\\", "\\\\").replace(":", "\\:")
        escaped_host = host.replace("\\", "\\\\").replace(":", "\\:")
        descriptor = os.open(
            password_file,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            stream.write(
                f"{escaped_host}:{port}:{escaped_database}:{escaped_user}:{escaped_password}\n"
            )
        environment["PGPASSFILE"] = str(password_file)

    options = dict(url.query)
    for query_key, env_key in (
        ("sslmode", "PGSSLMODE"),
        ("sslrootcert", "PGSSLROOTCERT"),
        ("sslcert", "PGSSLCERT"),
        ("sslkey", "PGSSLKEY"),
        ("connect_timeout", "PGCONNECT_TIMEOUT"),
    ):
        if query_key in options:
            environment[env_key] = str(options[query_key])
    command = [executable, "--no-owner", "--no-privileges", "--format=custom"]
    if url.host:
        command.extend(["--host", url.host])
    if url.port:
        command.extend(["--port", str(url.port)])
    if url.username:
        command.extend(["--username", url.username])
    if url.database:
        command.extend(["--dbname", url.database])
    command.extend(["--file", str(destination)])
    try:
        result = subprocess.run(
            command,
            env=environment,
            capture_output=True,
            check=False,
            text=True,
        )
        if result.returncode:
            raise RuntimeError(
                f"pg_dump failed with exit code {result.returncode}: {result.stderr.strip()}"
            )
    finally:
        password_file.unlink(missing_ok=True)


def _add_file(
    archive: tarfile.TarFile,
    path: Path,
    archive_name: str,
    manifest_entries: list[dict[str, object]],
) -> None:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Backup inputs must be regular files, not links: {path}")
    stat_result = path.stat()
    info = tarfile.TarInfo(archive_name)
    info.size = stat_result.st_size
    info.mode = stat_result.st_mode & 0o600
    info.mtime = int(stat_result.st_mtime)
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    with path.open("rb") as stream:
        reader = _HashingReader(stream)
        archive.addfile(info, reader)
    manifest_entries.append(
        {
            "path": archive_name,
            "size": info.size,
            "sha256": reader.digest.hexdigest(),
        }
    )


def _iter_input_files(path: Path):
    resolved = path.resolve(strict=True)
    if path.is_symlink():
        raise ValueError(f"Backup inputs must not be symbolic links: {path}")
    if resolved.is_file():
        yield resolved
        return
    if not resolved.is_dir():
        raise ValueError(f"Backup input must be a regular file or directory: {path}")
    for current, directories, files in os.walk(resolved, followlinks=False):
        current_path = Path(current)
        for name in sorted(directories):
            child = current_path / name
            if child.is_symlink():
                raise ValueError(f"Backup inputs must not contain symbolic links: {child}")
        for name in sorted(files):
            child = current_path / name
            if child.is_symlink() or not child.is_file():
                raise ValueError(f"Backup inputs must be regular files: {child}")
            yield child


def create_backup(
    output: Path,
    keyring: KeyRing,
    sqlite_path: Path | None = None,
    database_url: str | None = None,
    include_paths: tuple[Path, ...] = (),
) -> Path:
    if (sqlite_path is None) == (database_url is None):
        raise ValueError("Choose exactly one of sqlite_path or database_url")
    output_resolved = output.resolve()
    for include_path in include_paths:
        included = include_path.resolve(strict=True)
        if included.is_dir() and output_resolved.is_relative_to(included):
            raise ValueError("Backup output must not be inside an included directory")
        if included == output_resolved:
            raise ValueError("Backup output cannot also be a backup input")
    output.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        output.parent.chmod(0o700)
    with TemporaryDirectory(prefix=".geodata-backup-", dir=output.parent) as work_dir:
        work = Path(work_dir)
        database_snapshot = work / (
            "catalog.sqlite3" if sqlite_path is not None else "catalog.pgdump"
        )
        if sqlite_path is not None:
            _snapshot_sqlite(sqlite_path, database_snapshot)
            source_kind = "sqlite"
        else:
            _pg_dump(database_url or "", database_snapshot)
            source_kind = "postgresql"

        entries: list[dict[str, object]] = []
        seen_names = {"database/" + database_snapshot.name}
        with EncryptedBackupWriter(output, keyring) as encrypted:
            with tarfile.open(fileobj=encrypted, mode="w|gz") as archive:
                _add_file(
                    archive,
                    database_snapshot,
                    "database/" + database_snapshot.name,
                    entries,
                )
                for include_path in include_paths:
                    base_name = include_path.resolve(strict=True).name
                    for file_path in _iter_input_files(include_path):
                        relative = file_path.relative_to(include_path.resolve(strict=True))
                        name = PurePosixPath("datasets", base_name, *relative.parts).as_posix()
                        if name in seen_names:
                            raise ValueError(f"Duplicate backup archive path: {name}")
                        seen_names.add(name)
                        _add_file(archive, file_path, name, entries)
                manifest = {
                    "format": 1,
                    "created_at": datetime.now(UTC).isoformat(),
                    "database": source_kind,
                    "entries": entries,
                }
                encoded_manifest = json.dumps(
                    manifest,
                    ensure_ascii=False,
                    sort_keys=True,
                    indent=2,
                ).encode("utf-8")
                info = tarfile.TarInfo("manifest.json")
                info.size = len(encoded_manifest)
                info.mode = 0o600
                archive.addfile(info, io.BytesIO(encoded_manifest))
    return output


def _safe_member_path(root: Path, name: str) -> Path:
    member = PurePosixPath(name)
    if (
        member.is_absolute()
        or not member.parts
        or any(part in {"", ".", ".."} for part in member.parts)
    ):
        raise ValueError(f"Unsafe path in backup archive: {name}")
    destination = root.joinpath(*member.parts)
    if not destination.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"Unsafe path in backup archive: {name}")
    return destination


def _extract_archive(archive_path: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError(f"Restore destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{destination.name}.restore-", dir=destination.parent) as tmp:
        root = Path(tmp) / "restored"
        root.mkdir(mode=0o700)
        manifest_entries: dict[str, dict[str, object]] = {}
        with tarfile.open(archive_path, mode="r:gz") as archive:
            for member in archive:
                target = _safe_member_path(root, member.name)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True, mode=0o700)
                    continue
                if not member.isfile():
                    raise ValueError(f"Unsupported entry in backup archive: {member.name}")
                target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
                if target.exists():
                    raise ValueError(f"Duplicate path in backup archive: {member.name}")
                source = archive.extractfile(member)
                if source is None:
                    raise ValueError(f"Unable to read backup entry: {member.name}")
                digest = hashlib.sha256()
                descriptor = os.open(
                    target,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                    0o600,
                )
                with source, os.fdopen(descriptor, "wb") as stream:
                    size = 0
                    while block := source.read(_CHUNK_SIZE):
                        size += len(block)
                        digest.update(block)
                        stream.write(block)
                manifest_entries[member.name] = {
                    "size": size,
                    "sha256": digest.hexdigest(),
                }
        manifest_path = root / "manifest.json"
        if not manifest_path.is_file():
            raise ValueError("Backup archive has no manifest")
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            expected = {
                item["path"]: {"size": item["size"], "sha256": item["sha256"]}
                for item in manifest["entries"]
            }
        except (KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("Backup manifest is invalid") from exc
        if manifest.get("format") != 1 or expected != {
            path: value for path, value in manifest_entries.items() if path != "manifest.json"
        }:
            raise ValueError("Backup contents do not match the manifest")
        os.rename(root, destination)


def restore_backup(backup: Path, destination: Path, keyring: KeyRing) -> Path:
    if destination.exists():
        raise FileExistsError(f"Restore destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".geodata-decrypt-", dir=destination.parent) as work_dir:
        archive_path = Path(work_dir) / "backup.tar.gz"
        decrypt_backup(backup, archive_path, keyring)
        _extract_archive(archive_path, destination)
    return destination


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Create or restore encrypted data backups")
    subparsers = parser.add_subparsers(dest="command", required=True)
    backup_parser = subparsers.add_parser("create")
    backup_parser.add_argument("--output", type=Path, required=True)
    backup_parser.add_argument("--sqlite-path", type=Path)
    backup_parser.add_argument("--database-url")
    backup_parser.add_argument(
        "--include",
        type=Path,
        action="append",
        default=[],
        help="File or directory to include (may be repeated)",
    )
    restore_parser = subparsers.add_parser("restore")
    restore_parser.add_argument("--input", type=Path, required=True)
    restore_parser.add_argument("--destination", type=Path, required=True)
    parser.add_argument(
        "--keyring-file",
        type=Path,
        default=settings.field_encryption_key_file,
    )
    args = parser.parse_args()
    try:
        keyring = load_keyring(args.keyring_file)
        if args.command == "create":
            sqlite_path = args.sqlite_path
            database_url = args.database_url
            if sqlite_path is None and database_url is None:
                if settings.catalog_backend == "sqlite":
                    sqlite_path = settings.catalog_data_dir / "hub_catalog.sqlite3"
                else:
                    database_url = settings.database_url
            result = create_backup(
                args.output,
                keyring,
                sqlite_path=sqlite_path,
                database_url=database_url,
                include_paths=tuple(args.include),
            )
            print(f"Encrypted backup created: {result}")
        else:
            result = restore_backup(args.input, args.destination, keyring)
            print(f"Backup restored to isolated directory: {result}")
    except (OSError, ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1) from exc


if __name__ == "__main__":
    main()
