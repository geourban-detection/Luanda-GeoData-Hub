from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.catalog.repository import CatalogRepository
from scripts.migrate_sqlite_to_postgres import (
    _assert_empty_destination,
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

    backup_path = backup_sqlite(catalog_path, tmp_path / "backups")

    assert backup_path.is_file()
    assert catalog_path.read_bytes() == original_bytes
    backup = inspect_sqlite(backup_path)
    assert backup["counts"] == {
        "scenes": 2,
        "acquisitions": 1,
        "composites": 1,
        "analyses": 1,
        "auth_users": 0,
        "auth_tokens": 0,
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
