from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.security.crypto import KeyRing
from scripts.backup_data import create_backup, restore_backup


def test_encrypted_backup_restores_catalog_and_geospatial_files(tmp_path: Path) -> None:
    catalog = tmp_path / "hub_catalog.sqlite3"
    with sqlite3.connect(catalog) as connection:
        connection.execute("CREATE TABLE sample (value TEXT NOT NULL)")
        connection.execute("INSERT INTO sample VALUES ('fictional-data')")
    datasets = tmp_path / "processed"
    datasets.mkdir()
    (datasets / "scene.tif").write_bytes(b"fictional-raster-bytes")
    keyring = KeyRing.generate()
    encrypted = tmp_path / "backups" / "hub.lghbak"

    create_backup(
        encrypted,
        keyring,
        sqlite_path=catalog,
        include_paths=(datasets,),
    )

    assert encrypted.read_bytes().startswith(b"LGHBAK01")
    restored = restore_backup(encrypted, tmp_path / "restored", keyring)
    restored_catalog = restored / "database" / "catalog.sqlite3"
    with sqlite3.connect(restored_catalog) as connection:
        assert connection.execute("SELECT value FROM sample").fetchone() == ("fictional-data",)
    assert (
        restored / "datasets" / "processed" / "scene.tif"
    ).read_bytes() == b"fictional-raster-bytes"


def test_encrypted_backup_rejects_tampering_and_preserves_no_partial_restore(
    tmp_path: Path,
) -> None:
    catalog = tmp_path / "catalog.sqlite3"
    with sqlite3.connect(catalog):
        pass
    keyring = KeyRing.generate()
    encrypted = tmp_path / "catalog.lghbak"
    create_backup(encrypted, keyring, sqlite_path=catalog)
    contents = bytearray(encrypted.read_bytes())
    contents[len(contents) // 2] ^= 1
    encrypted.write_bytes(contents)
    destination = tmp_path / "restore"

    with pytest.raises(ValueError, match="authentication failed"):
        restore_backup(encrypted, destination, keyring)

    assert not destination.exists()


def test_backup_refuses_output_inside_included_data_directory(tmp_path: Path) -> None:
    catalog = tmp_path / "catalog.sqlite3"
    with sqlite3.connect(catalog):
        pass
    output = tmp_path / "data" / "backup.lghbak"
    data = tmp_path / "data"
    data.mkdir()
    keyring = KeyRing.generate()

    with pytest.raises(ValueError, match="inside an included directory"):
        create_backup(output, keyring, sqlite_path=catalog, include_paths=(data,))
