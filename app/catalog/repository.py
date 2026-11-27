from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

_LOCK = threading.RLock()


class CatalogRepository:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with _LOCK, self._connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS scenes (
                    id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    acquired_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS acquisitions (
                    id TEXT PRIMARY KEY,
                    scene_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS composites (
                    id TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    def upsert_scenes(self, scenes: list[dict[str, Any]]) -> None:
        now = self._now()
        with _LOCK, self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO scenes (id, source, payload_json, acquired_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    source=excluded.source,
                    payload_json=excluded.payload_json,
                    acquired_at=excluded.acquired_at,
                    updated_at=excluded.updated_at
                """,
                [
                    (
                        scene["id"],
                        scene["source"],
                        json.dumps(scene, ensure_ascii=False),
                        scene.get("acquired_at"),
                        now,
                    )
                    for scene in scenes
                ],
            )

    def list_scenes(self, limit: int = 100) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM scenes ORDER BY acquired_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [json.loads(row["payload_json"]) for row in rows]

    def get_scene(self, scene_id: str) -> dict[str, Any] | None:
        with _LOCK, self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM scenes WHERE id=?", (scene_id,)
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def create_acquisition(self, scene_id: str, source: str) -> dict[str, Any]:
        now = self._now()
        record = {
            "id": str(uuid4()),
            "scene_id": scene_id,
            "status": "pending",
            "source": source,
            "raw_directory": "",
            "prepared_path": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
            "sha256": None,
        }
        with _LOCK, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO acquisitions
                (id, scene_id, payload_json, status, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (record["id"], scene_id, json.dumps(record), record["status"], now),
            )
        return record

    def update_acquisition(self, acquisition_id: str, **changes: Any) -> dict[str, Any] | None:
        record = self.get_acquisition(acquisition_id)
        if record is None:
            return None
        record.update(changes)
        record["updated_at"] = self._now()
        with _LOCK, self._connect() as connection:
            connection.execute(
                "UPDATE acquisitions SET payload_json=?, status=?, updated_at=? WHERE id=?",
                (
                    json.dumps(record),
                    record["status"],
                    record["updated_at"],
                    acquisition_id,
                ),
            )
        return record

    def get_acquisition(self, acquisition_id: str) -> dict[str, Any] | None:
        with _LOCK, self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM acquisitions WHERE id=?", (acquisition_id,)
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

    def create_composite(
        self,
        scene_ids: list[str],
        start: str | None,
        end: str | None,
    ) -> dict[str, Any]:
        now = self._now()
        record = {
            "id": str(uuid4()),
            "status": "pending",
            "scene_ids": scene_ids,
            "start": start,
            "end": end,
            "path": None,
            "provenance": {},
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        with _LOCK, self._connect() as connection:
            connection.execute(
                "INSERT INTO composites (id, payload_json, status, updated_at) VALUES (?, ?, ?, ?)",
                (record["id"], json.dumps(record), record["status"], now),
            )
        return record

    def update_composite(self, composite_id: str, **changes: Any) -> dict[str, Any] | None:
        record = self.get_composite(composite_id)
        if record is None:
            return None
        record.update(changes)
        record["updated_at"] = self._now()
        with _LOCK, self._connect() as connection:
            connection.execute(
                "UPDATE composites SET payload_json=?, status=?, updated_at=? WHERE id=?",
                (
                    json.dumps(record),
                    record["status"],
                    record["updated_at"],
                    composite_id,
                ),
            )
        return record

    def get_composite(self, composite_id: str) -> dict[str, Any] | None:
        with _LOCK, self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM composites WHERE id=?", (composite_id,)
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None
