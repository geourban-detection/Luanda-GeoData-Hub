from __future__ import annotations

import json
import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

_LOCK = threading.RLock()
PRODUCT_CATEGORIES = ("original", "clipped", "masked", "cogs", "previews")


def _scene_products(scene: dict[str, Any]) -> dict[str, dict[str, str]]:
    stored = scene.get("products") or {}
    return {
        category: dict(stored.get(category) or {})
        for category in PRODUCT_CATEGORIES
    }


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
                CREATE TABLE IF NOT EXISTS analyses (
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
        prepared_scenes = []
        for incoming in scenes:
            incoming_scene = dict(incoming)
            existing = self.get_scene(incoming_scene["id"])
            # Provider refreshes should update provider-owned fields without
            # discarding operational metadata recorded by local processing.
            scene = {**(existing or {}), **incoming_scene}
            if existing:
                for key in ("readiness_status", "local_available_bands", "quality_metadata"):
                    if incoming_scene.get(key) is None and existing.get(key) is not None:
                        scene[key] = existing[key]
            products = _scene_products(existing or {})
            for category, paths in _scene_products(scene).items():
                products[category].update(paths)
            scene["products"] = products
            prepared_scenes.append(scene)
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
                    for scene in prepared_scenes
                ],
            )

    def list_scenes(self, limit: int = 100) -> list[dict[str, Any]]:
        with _LOCK, self._connect() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM scenes ORDER BY acquired_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        scenes = [json.loads(row["payload_json"]) for row in rows]
        for scene in scenes:
            scene["products"] = _scene_products(scene)
        return scenes

    def get_scene(self, scene_id: str) -> dict[str, Any] | None:
        with _LOCK, self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM scenes WHERE id=?", (scene_id,)
            ).fetchone()
        if row is None:
            return None
        scene = json.loads(row["payload_json"])
        scene["products"] = _scene_products(scene)
        return scene

    def register_scene_products(
        self,
        scene_id: str,
        category: str,
        paths: dict[str, str],
    ) -> dict[str, Any]:
        if category not in PRODUCT_CATEGORIES:
            raise ValueError(f"Unsupported product category: {category}")
        scene = self.get_scene(scene_id)
        if scene is None:
            raise KeyError(f"Scene not found: {scene_id}")
        products = _scene_products(scene)
        products[category].update(paths)
        scene["products"] = products
        with _LOCK, self._connect() as connection:
            connection.execute(
                "UPDATE scenes SET payload_json=?, updated_at=? WHERE id=?",
                (json.dumps(scene, ensure_ascii=False), self._now(), scene_id),
            )
        return scene

    def set_scene_products(
        self,
        scene_id: str,
        category: str,
        paths: dict[str, str],
    ) -> dict[str, Any]:
        if category not in PRODUCT_CATEGORIES:
            raise ValueError(f"Unsupported product category: {category}")
        scene = self.get_scene(scene_id)
        if scene is None:
            raise KeyError(f"Scene not found: {scene_id}")
        products = _scene_products(scene)
        products[category] = dict(paths)
        scene["products"] = products
        with _LOCK, self._connect() as connection:
            connection.execute(
                "UPDATE scenes SET payload_json=?, updated_at=? WHERE id=?",
                (json.dumps(scene, ensure_ascii=False), self._now(), scene_id),
            )
        return scene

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

    def claim_next_job(self, table: str) -> dict[str, Any] | None:
        if table not in {"acquisitions", "composites", "analyses"}:
            raise ValueError(f"Unsupported job table: {table}")
        with _LOCK, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                f"SELECT id, payload_json FROM {table} WHERE status='pending' "
                "ORDER BY updated_at, id LIMIT 1"
            ).fetchone()
            if row is None:
                connection.commit()
                return None
            record = json.loads(row["payload_json"])
            record["status"] = "running"
            record["updated_at"] = self._now()
            connection.execute(
                f"UPDATE {table} SET payload_json=?, status='running', updated_at=? WHERE id=?",
                (json.dumps(record), record["updated_at"], row["id"]),
            )
            connection.commit()
            return record

    def requeue_running_jobs(self) -> int:
        recovered = 0
        now = self._now()
        with _LOCK, self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            for table in ("acquisitions", "composites", "analyses"):
                rows = connection.execute(
                    f"SELECT id, payload_json FROM {table} WHERE status='running'"
                ).fetchall()
                for row in rows:
                    record = json.loads(row["payload_json"])
                    record["status"] = "pending"
                    record["updated_at"] = now
                    connection.execute(
                        f"UPDATE {table} SET payload_json=?, status='pending', updated_at=? "
                        "WHERE id=?",
                        (json.dumps(record), now, row["id"]),
                    )
                    recovered += 1
            connection.commit()
        return recovered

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

    def create_analysis(
        self,
        earlier_scene_id: str,
        later_scene_id: str,
        index_name: str,
    ) -> dict[str, Any]:
        now = self._now()
        record = {
            "id": str(uuid4()),
            "status": "pending",
            "earlier_scene_id": earlier_scene_id,
            "later_scene_id": later_scene_id,
            "index": index_name,
            "result": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
        }
        with _LOCK, self._connect() as connection:
            connection.execute(
                "INSERT INTO analyses (id, payload_json, status, updated_at) VALUES (?, ?, ?, ?)",
                (record["id"], json.dumps(record), record["status"], now),
            )
        return record

    def update_analysis(self, analysis_id: str, **changes: Any) -> dict[str, Any] | None:
        record = self.get_analysis(analysis_id)
        if record is None:
            return None
        record.update(changes)
        record["updated_at"] = self._now()
        with _LOCK, self._connect() as connection:
            connection.execute(
                "UPDATE analyses SET payload_json=?, status=?, updated_at=? WHERE id=?",
                (
                    json.dumps(record, ensure_ascii=False),
                    record["status"],
                    record["updated_at"],
                    analysis_id,
                ),
            )
        return record

    def get_analysis(self, analysis_id: str) -> dict[str, Any] | None:
        with _LOCK, self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM analyses WHERE id=?", (analysis_id,)
            ).fetchone()
        return json.loads(row["payload_json"]) if row else None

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
