from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from uuid import uuid4

from sqlalchemy import create_engine, func, inspect, select
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.auth.repository import AuthAuditEvent, AuthToken, AuthUser  # noqa: E402
from app.catalog.postgres_models import (  # noqa: E402
    AcquisitionRow,
    AnalysisRow,
    CompositeRow,
    CompositeSceneRow,
    SceneRow,
)
from app.security.backups import decrypt_backup, encrypt_backup  # noqa: E402
from app.security.crypto import KeyRing  # noqa: E402

TABLES = ("scenes", "acquisitions", "composites", "analyses")
AUTH_CORE_TABLES = ("auth_users", "auth_tokens")
AUTH_TABLES = (*AUTH_CORE_TABLES, "auth_audit_events")
MIGRATION_TABLES = (*TABLES, *AUTH_TABLES)
CATALOG_TABLES = {*MIGRATION_TABLES, "composite_scenes"}


def read_rows(path: Path, table: str) -> list[dict[str, Any]]:
    uri = path.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(f"SELECT * FROM {table}").fetchall()
    result = []
    for row in rows:
        record = dict(row)
        if table == "auth_users":
            record["is_active"] = bool(record["is_active"])
            record["role"] = record.get("role", "viewer")
            record.setdefault("name_ciphertext", None)
            record.setdefault("email_ciphertext", None)
            record.setdefault("email_lookup_hash", None)
            record.setdefault("updated_at", record["created_at"])
        if "payload_json" in record:
            record["payload"] = json.loads(record.pop("payload_json"))
            if not isinstance(record["payload"], dict):
                raise ValueError(f"{table} {record['id']} payload must be a JSON object")
        result.append(record)
    return result


def inspect_sqlite(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"SQLite catalog not found: {path}")
    uri = path.resolve().as_uri() + "?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    missing = sorted(set(TABLES) - tables)
    if missing:
        raise ValueError(f"SQLite catalog is missing required tables: {missing}")
    found_auth_core = set(AUTH_CORE_TABLES).intersection(tables)
    if found_auth_core and found_auth_core != set(AUTH_CORE_TABLES):
        raise ValueError(
            "SQLite catalog has an incomplete authentication schema: "
            f"{sorted(found_auth_core)}"
        )

    rows = {
        table: read_rows(path, table) if table in tables else []
        for table in MIGRATION_TABLES
    }
    scene_ids = {row["id"] for row in rows["scenes"]}
    orphan_acquisitions = [
        row["id"] for row in rows["acquisitions"] if row["scene_id"] not in scene_ids
    ]
    orphan_composite_scenes = [
        (row["id"], scene_id)
        for row in rows["composites"]
        for scene_id in row["payload"].get("scene_ids", [])
        if scene_id not in scene_ids
    ]
    orphan_analyses = [
        row["id"]
        for row in rows["analyses"]
        if row["payload"].get("earlier_scene_id") not in scene_ids
        or row["payload"].get("later_scene_id") not in scene_ids
    ]
    auth_user_ids = {row["id"] for row in rows["auth_users"]}
    orphan_auth_tokens = [
        row["token_hash"]
        for row in rows["auth_tokens"]
        if row["user_id"] not in auth_user_ids
    ]
    orphan_auth_audit_events = [
        row["id"]
        for row in rows["auth_audit_events"]
        if row["target_user_id"] not in auth_user_ids
    ]
    return {
        "integrity_check": integrity,
        "counts": {table: len(rows[table]) for table in MIGRATION_TABLES},
        "orphan_acquisitions": orphan_acquisitions,
        "orphan_composite_scenes": orphan_composite_scenes,
        "orphan_analyses": orphan_analyses,
        "orphan_auth_tokens": orphan_auth_tokens,
        "orphan_auth_audit_events": orphan_auth_audit_events,
        "rows": rows,
    }


def backup_sqlite(path: Path, backup_dir: Path, keyring: KeyRing) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "posix":
        backup_dir.chmod(0o700)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = backup_dir / f"{path.name}.{timestamp}.{uuid4().hex[:8]}.lghbak"
    with TemporaryDirectory(prefix=".sqlite-snapshot-", dir=backup_dir) as temporary_dir:
        snapshot = Path(temporary_dir) / path.name
        descriptor = os.open(snapshot, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        os.close(descriptor)
        with sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True) as source:
            with sqlite3.connect(snapshot) as target:
                source.backup(target)
        encrypt_backup(snapshot, destination, keyring)
    return destination


def inspect_destination(database_url: str) -> dict[str, Any]:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    alembic_config = Config(str(ROOT / "alembic.ini"))
    current_head = ScriptDirectory.from_config(alembic_config).get_current_head()
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        inspector = inspect(engine)
        existing_tables = set(inspector.get_table_names())
        counts = {}
        for table, model in (
            ("scenes", SceneRow),
            ("acquisitions", AcquisitionRow),
            ("composites", CompositeRow),
            ("analyses", AnalysisRow),
            ("auth_users", AuthUser),
            ("auth_tokens", AuthToken),
            ("auth_audit_events", AuthAuditEvent),
            ("composite_scenes", CompositeSceneRow),
        ):
            if table in existing_tables:
                with engine.connect() as connection:
                    counts[table] = int(
                        connection.scalar(
                            select(func.count()).select_from(model.__table__)
                        )
                    )
            else:
                counts[table] = 0
        revision = None
        if "alembic_version" in existing_tables:
            with engine.connect() as connection:
                revision = connection.exec_driver_sql(
                    "SELECT version_num FROM alembic_version"
                ).scalar_one_or_none()
        resumable = (
            CATALOG_TABLES.issubset(existing_tables)
            and current_head is not None
            and revision == current_head
            and not any(counts.values())
        )
        return {
            "tables": sorted(existing_tables),
            "counts": counts,
            "alembic_revision": revision,
            "expected_alembic_head": current_head,
            "resumable_empty_schema": resumable,
        }
    finally:
        engine.dispose()


def _assert_empty_destination(destination: dict[str, Any]) -> None:
    populated = {
        table: count
        for table, count in destination["counts"].items()
        if count
    }
    if populated:
        raise ValueError(
            "Destination catalog must be empty; refusing to overwrite data: "
            f"{populated}"
        )
    existing_catalog_tables = CATALOG_TABLES.intersection(destination["tables"])
    if existing_catalog_tables and not destination.get("resumable_empty_schema"):
        raise ValueError(
            "Destination already has catalog schema that is not a complete empty "
            "Alembic head; refusing to migrate into it: "
            f"{sorted(existing_catalog_tables)}"
        )


def _run_alembic(database_url: str) -> None:
    from alembic import command
    from alembic.config import Config

    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    previous_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = database_url
    try:
        command.upgrade(config, "head")
    finally:
        if previous_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous_url


def _insert_rows(
    database_url: str,
    rows: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        with Session(engine) as session, session.begin():
            for row in rows["scenes"]:
                payload = row["payload"]
                geometry = payload.get("geometry")
                geometry_value = (
                    func.ST_SetSRID(
                        func.ST_GeomFromGeoJSON(json.dumps(geometry)),
                        4326,
                    )
                    if geometry
                    else None
                )
                session.add(
                    SceneRow(
                        id=row["id"],
                        source=row["source"],
                        payload=payload,
                        geometry=geometry_value,
                        acquired_at=row["acquired_at"],
                        updated_at=row["updated_at"],
                    )
                )
            session.flush()

            for row in rows["acquisitions"]:
                payload = row["payload"]
                session.add(
                    AcquisitionRow(
                        id=row["id"],
                        scene_id=row["scene_id"],
                        payload=payload,
                        status=row["status"],
                        idempotency_key=payload.get("idempotency_key"),
                        updated_at=row["updated_at"],
                    )
                )
            for row in rows["composites"]:
                payload = row["payload"]
                session.add(
                    CompositeRow(
                        id=row["id"],
                        payload=payload,
                        status=row["status"],
                        idempotency_key=payload.get("idempotency_key"),
                        updated_at=row["updated_at"],
                    )
                )
                session.flush()
                session.add_all(
                    CompositeSceneRow(
                        composite_id=row["id"],
                        scene_id=scene_id,
                        ordinal=ordinal,
                    )
                    for ordinal, scene_id in enumerate(payload.get("scene_ids", []))
                )
            for row in rows["analyses"]:
                payload = row["payload"]
                session.add(
                    AnalysisRow(
                        id=row["id"],
                        earlier_scene_id=payload["earlier_scene_id"],
                        later_scene_id=payload["later_scene_id"],
                        index_name=payload["index"],
                        payload=payload,
                        status=row["status"],
                        idempotency_key=payload.get("idempotency_key"),
                        updated_at=row["updated_at"],
                    )
                )
            for row in rows["auth_users"]:
                session.add(
                    AuthUser(
                        id=row["id"],
                        username=row["username"],
                        password_hash=row["password_hash"],
                        is_active=row["is_active"],
                        role=row["role"],
                        created_at=row["created_at"],
                        name_ciphertext=row.get("name_ciphertext"),
                        email_ciphertext=row.get("email_ciphertext"),
                        email_lookup_hash=row.get("email_lookup_hash"),
                        updated_at=row.get("updated_at") or row["created_at"],
                    )
                )
            session.flush()
            for row in rows["auth_tokens"]:
                session.add(
                    AuthToken(
                        token_hash=row["token_hash"],
                        user_id=row["user_id"],
                        created_at=row["created_at"],
                        expires_at=row["expires_at"],
                        revoked_at=row["revoked_at"],
                    )
                )
            for row in rows["auth_audit_events"]:
                session.add(
                    AuthAuditEvent(
                        id=row["id"],
                        actor=row["actor"],
                        action=row["action"],
                        target_user_id=row["target_user_id"],
                        details_json=row["details_json"],
                        created_at=row["created_at"],
                    )
                )
        with Session(engine) as session:
            migrated_rows: dict[str, list[dict[str, Any]]] = {
                "scenes": [
                    {
                        "id": row.id,
                        "payload": row.payload,
                        "source": row.source,
                        "acquired_at": row.acquired_at,
                        "updated_at": row.updated_at,
                    }
                    for row in session.scalars(select(SceneRow)).all()
                ],
                "acquisitions": [
                    {
                        "id": row.id,
                        "payload": row.payload,
                        "scene_id": row.scene_id,
                        "status": row.status,
                        "updated_at": row.updated_at,
                    }
                    for row in session.scalars(select(AcquisitionRow)).all()
                ],
                "composites": [
                    {
                        "id": row.id,
                        "payload": row.payload,
                        "status": row.status,
                        "updated_at": row.updated_at,
                    }
                    for row in session.scalars(select(CompositeRow)).all()
                ],
                "analyses": [
                    {
                        "id": row.id,
                        "payload": row.payload,
                        "status": row.status,
                        "updated_at": row.updated_at,
                    }
                    for row in session.scalars(select(AnalysisRow)).all()
                ],
                "auth_users": [
                    {
                        "id": row.id,
                        "username": row.username,
                        "password_hash": row.password_hash,
                        "is_active": row.is_active,
                        "role": row.role,
                        "created_at": row.created_at,
                        "name_ciphertext": row.name_ciphertext,
                        "email_ciphertext": row.email_ciphertext,
                        "email_lookup_hash": row.email_lookup_hash,
                        "updated_at": row.updated_at,
                    }
                    for row in session.scalars(select(AuthUser)).all()
                ],
                "auth_tokens": [
                    {
                        "token_hash": row.token_hash,
                        "user_id": row.user_id,
                        "created_at": row.created_at,
                        "expires_at": row.expires_at,
                        "revoked_at": row.revoked_at,
                    }
                    for row in session.scalars(select(AuthToken)).all()
                ],
                "auth_audit_events": [
                    {
                        "id": row.id,
                        "actor": row.actor,
                        "action": row.action,
                        "target_user_id": row.target_user_id,
                        "details_json": row.details_json,
                        "created_at": row.created_at,
                    }
                    for row in session.scalars(select(AuthAuditEvent)).all()
                ],
            }
            counts = {
                "scenes": session.scalar(select(func.count()).select_from(SceneRow)),
                "acquisitions": session.scalar(
                    select(func.count()).select_from(AcquisitionRow)
                ),
                "composites": session.scalar(
                    select(func.count()).select_from(CompositeRow)
                ),
                "analyses": session.scalar(select(func.count()).select_from(AnalysisRow)),
                "auth_users": session.scalar(select(func.count()).select_from(AuthUser)),
                "auth_tokens": session.scalar(select(func.count()).select_from(AuthToken)),
                "auth_audit_events": session.scalar(
                    select(func.count()).select_from(AuthAuditEvent)
                ),
            }
            counts["composite_scenes"] = session.scalar(
                select(func.count()).select_from(CompositeSceneRow)
            )
            expected_composite_scenes = sum(
                len(row["payload"].get("scene_ids", []))
                for row in rows["composites"]
            )
            if counts["composite_scenes"] != expected_composite_scenes:
                raise RuntimeError(
                    "Composite scene relationship count mismatch: "
                    f"expected={expected_composite_scenes}, "
                    f"actual={counts['composite_scenes']}"
                )
            return {
                "counts": {table: counts[table] for table in MIGRATION_TABLES},
                "payload_sha256": _payload_digest(migrated_rows),
            }
    finally:
        engine.dispose()


def _payload_digest(rows: dict[str, list[dict[str, Any]]]) -> str:
    digest = hashlib.sha256()
    for table in MIGRATION_TABLES:
        key = "token_hash" if table == "auth_tokens" else "id"
        for row in sorted(rows[table], key=lambda item: item[key]):
            if table == "auth_users":
                record = {
                    "id": row["id"],
                    "username": row["username"],
                    "password_hash": row["password_hash"],
                    "is_active": row["is_active"],
                    "role": row["role"],
                    "created_at": row["created_at"],
                    "name_ciphertext": row.get("name_ciphertext"),
                    "email_ciphertext": row.get("email_ciphertext"),
                    "email_lookup_hash": row.get("email_lookup_hash"),
                    "updated_at": row.get("updated_at") or row["created_at"],
                }
            elif table == "auth_tokens":
                record = {
                    "token_hash": row["token_hash"],
                    "user_id": row["user_id"],
                    "created_at": row["created_at"],
                    "expires_at": row["expires_at"],
                    "revoked_at": row["revoked_at"],
                }
            elif table == "auth_audit_events":
                record = {
                    "id": row["id"],
                    "actor": row["actor"],
                    "action": row["action"],
                    "target_user_id": row["target_user_id"],
                    "details_json": row["details_json"],
                    "created_at": row["created_at"],
                }
            else:
                record = {
                    "id": row["id"],
                    "payload": row["payload"],
                    "source": row.get("source"),
                    "scene_id": row.get("scene_id"),
                    "status": row.get("status"),
                    "acquired_at": row.get("acquired_at"),
                    "updated_at": row.get("updated_at"),
                }
            payload = json.dumps(
                record,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            digest.update(table.encode())
            digest.update(payload.encode("utf-8"))
    return digest.hexdigest()


def migrate(
    sqlite_path: Path,
    database_url: str,
    backup_dir: Path,
    keyring: KeyRing,
) -> dict[str, Any]:
    source = inspect_sqlite(sqlite_path)
    if source["integrity_check"] != "ok":
        raise ValueError(f"SQLite integrity check failed: {source['integrity_check']}")
    orphans = {
        key: value
        for key, value in source.items()
        if key.startswith("orphan_") and value
    }
    if orphans:
        raise ValueError(f"Source catalog contains orphan records: {orphans}")
    destination = inspect_destination(database_url)
    _assert_empty_destination(destination)

    backup = backup_sqlite(sqlite_path, backup_dir, keyring)
    with TemporaryDirectory(prefix=".sqlite-restore-", dir=backup_dir) as temporary_dir:
        snapshot = Path(temporary_dir) / sqlite_path.name
        decrypt_backup(backup, snapshot, keyring)
        backup_source = inspect_sqlite(snapshot)
        if _payload_digest(source["rows"]) != _payload_digest(backup_source["rows"]):
            raise RuntimeError("Encrypted migration backup does not match the source")
        _run_alembic(database_url)
        migrated = _insert_rows(database_url, backup_source["rows"])
    expected_counts = backup_source["counts"]
    if migrated["counts"] != expected_counts:
        raise RuntimeError(
            f"Migration count mismatch: expected={expected_counts}, "
            f"actual={migrated['counts']}"
        )
    source_digest = _payload_digest(backup_source["rows"])
    if migrated["payload_sha256"] != source_digest:
        raise RuntimeError(
            "Migration payload digest mismatch: "
            f"source={source_digest}, destination={migrated['payload_sha256']}"
        )
    return {
        "status": "completed",
        "source_counts": expected_counts,
        "destination_counts": migrated["counts"],
        "source_payload_sha256": source_digest,
        "destination_payload_sha256": migrated["payload_sha256"],
        "backup_path": str(backup),
        "source_preserved": sqlite_path.is_file(),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=ROOT / "data/catalog/hub_catalog.sqlite3",
    )
    parser.add_argument("--database-url")
    parser.add_argument(
        "--backup-dir",
        type=Path,
        default=ROOT / "data/catalog/backups",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--report-path", type=Path)
    parser.add_argument(
        "--keyring-file",
        type=Path,
        default=Path("./secrets/field-encryption-keyring.json"),
    )
    args = parser.parse_args()

    if args.dry_run == args.execute:
        parser.error("choose exactly one of --dry-run or --execute")
    source = inspect_sqlite(args.sqlite_path)
    report: dict[str, Any] = {
        "dry_run": args.dry_run,
        "source": str(args.sqlite_path),
        "source_integrity": source["integrity_check"],
        "source_counts": source["counts"],
        "orphan_acquisitions": source["orphan_acquisitions"],
        "orphan_composite_scenes": source["orphan_composite_scenes"],
        "orphan_analyses": source["orphan_analyses"],
        "orphan_auth_tokens": source["orphan_auth_tokens"],
        "orphan_auth_audit_events": source["orphan_auth_audit_events"],
        "safe_to_migrate": (
            source["integrity_check"] == "ok"
            and not source["orphan_acquisitions"]
            and not source["orphan_composite_scenes"]
            and not source["orphan_analyses"]
            and not source["orphan_auth_tokens"]
            and not source["orphan_auth_audit_events"]
        ),
    }
    if args.database_url:
        destination = inspect_destination(args.database_url)
        report["destination"] = destination
        destination_is_empty = not any(destination["counts"].values()) and (
            not CATALOG_TABLES.intersection(destination["tables"])
            or destination["resumable_empty_schema"]
        )
        report["safe_to_migrate"] = report["safe_to_migrate"] and destination_is_empty
    if args.execute:
        if not args.database_url:
            parser.error("--database-url is required with --execute")
        from app.security.crypto import load_keyring

        report.update(
            migrate(
                args.sqlite_path,
                args.database_url,
                args.backup_dir,
                load_keyring(args.keyring_file),
            )
        )
        if args.report_path:
            args.report_path.parent.mkdir(parents=True, exist_ok=True)
            args.report_path.write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
