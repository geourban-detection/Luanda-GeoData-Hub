from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from app.catalog.repository import CatalogRepository
from app.security.backups import decrypt_backup
from app.security.crypto import KeyRing
from scripts.migrate_sqlite_to_postgres import (
    _assert_empty_destination,
    _run_alembic,
    backup_sqlite,
    inspect_sqlite,
)


def _sample_catalog(path: Path) -> CatalogRepository:
    repository = CatalogRepository(path)
    repository.upsert_scenes(
        [
            {
                "id": "scene-1",
                "source": "test-provider",
                "acquired_at": "2024-01-01T00:00:00Z",
                "geometry": {
                    "type": "Point",
                    "coordinates": [13.2, -8.8],
                },
            },
            {
                "id": "scene-2",
                "source": "test-provider",
                "acquired_at": "2024-02-01T00:00:00Z",
            },
        ]
    )
    repository.create_acquisition("scene-1", "test-provider")
    repository.create_composite(["scene-1", "scene-2"], None, None)
    repository.create_analysis("scene-1", "scene-2", "ndvi")
    return repository


def test_migration_inspection_detects_valid_fictional_catalog(tmp_path: Path) -> None:
    catalog_path = tmp_path / "source.sqlite3"
    _sample_catalog(catalog_path)

    report = inspect_sqlite(catalog_path)

    assert report["integrity_check"] == "ok"
    assert report["counts"] == {
        "scenes": 2,
        "acquisitions": 1,
        "composites": 1,
        "analyses": 1,
        "auth_users": 0,
        "auth_tokens": 0,
        "auth_audit_events": 0,
    }
    assert report["orphan_acquisitions"] == []
    assert report["orphan_composite_scenes"] == []
    assert report["orphan_analyses"] == []


def test_migration_inspection_reports_orphan_records(tmp_path: Path) -> None:
    catalog_path = tmp_path / "source.sqlite3"
    repository = _sample_catalog(catalog_path)
    repository.create_acquisition("missing-scene", "test-provider")

    report = inspect_sqlite(catalog_path)

    assert len(report["orphan_acquisitions"]) == 1


def test_backup_preserves_original_and_all_fictional_rows(tmp_path: Path) -> None:
    catalog_path = tmp_path / "source.sqlite3"
    _sample_catalog(catalog_path)
    original_bytes = catalog_path.read_bytes()
    keyring = KeyRing.generate()

    backup_path = backup_sqlite(catalog_path, tmp_path / "backups", keyring)

    assert backup_path.is_file()
    assert not backup_path.read_bytes().startswith(b"SQLite format 3")
    assert catalog_path.read_bytes() == original_bytes
    restored_path = tmp_path / "restored.sqlite3"
    decrypt_backup(backup_path, restored_path, keyring)
    backup = inspect_sqlite(restored_path)
    assert backup["counts"] == {
        "scenes": 2,
        "acquisitions": 1,
        "composites": 1,
        "analyses": 1,
        "auth_users": 0,
        "auth_tokens": 0,
        "auth_audit_events": 0,
    }


def test_migration_inspection_refuses_malformed_json_payload(tmp_path: Path) -> None:
    catalog_path = tmp_path / "source.sqlite3"
    _sample_catalog(catalog_path)
    with sqlite3.connect(catalog_path) as connection:
        connection.execute(
            "UPDATE scenes SET payload_json=? WHERE id=?",
            ("not-json", "scene-1"),
        )

    try:
        inspect_sqlite(catalog_path)
    except json.JSONDecodeError:
        return
    raise AssertionError("Malformed source metadata should fail inspection")


def test_migration_refuses_even_an_empty_existing_catalog_schema() -> None:
    destination = {
        "tables": ["scenes", "postgis_extension_table"],
        "counts": {
            "scenes": 0,
            "acquisitions": 0,
            "composites": 0,
            "analyses": 0,
        },
    }

    try:
        _assert_empty_destination(destination)
    except ValueError as exc:
        assert "already has catalog schema" in str(exc)
        return
    raise AssertionError("An existing empty catalog schema must be refused")


def test_alembic_uses_explicit_target_over_environment(monkeypatch) -> None:
    target = "postgresql+psycopg://target.example.test/geodata"
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://other/geodata")
    observed: dict[str, str] = {}

    def fake_upgrade(config, revision: str) -> None:
        observed["environment"] = os.environ["DATABASE_URL"]
        observed["config"] = config.get_main_option("sqlalchemy.url")
        observed["revision"] = revision

    monkeypatch.setattr("alembic.command.upgrade", fake_upgrade)

    _run_alembic(target)

    assert observed == {
        "environment": target,
        "config": target,
        "revision": "head",
    }
    assert os.environ["DATABASE_URL"] == "postgresql+psycopg://other/geodata"
