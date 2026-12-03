from __future__ import annotations

import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.catalog.postgres_models import (
    AcquisitionRow,
    AnalysisRow,
    CompositeRow,
    CompositeSceneRow,
    SceneRow,
)
from app.catalog.repository import PRODUCT_CATEGORIES, _scene_products

_TABLE_MODELS = {
    "acquisitions": AcquisitionRow,
    "composites": CompositeRow,
    "analyses": AnalysisRow,
}
_WORKER_LOCK_KEY = 731_504_221


class SQLAlchemyCatalogRepository:
    def __init__(self, database_url: str):
        if not database_url.startswith("postgresql"):
            raise ValueError("SQLAlchemy catalog backend currently requires PostgreSQL")
        self.engine = create_engine(
            database_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=5,
        )
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @contextmanager
    def worker_lock(self):
        with self.engine.connect() as connection:
            acquired = connection.exec_driver_sql(
                "SELECT pg_try_advisory_lock(%s)",
                (_WORKER_LOCK_KEY,),
            ).scalar_one()
            if not acquired:
                raise RuntimeError("Another worker already owns the PostgreSQL catalog")
            try:
                yield
            finally:
                connection.exec_driver_sql(
                    "SELECT pg_advisory_unlock(%s)",
                    (_WORKER_LOCK_KEY,),
                )

    def _scene_dict(self, row: SceneRow) -> dict[str, Any]:
        scene = dict(row.payload)
        scene["id"] = row.id
        scene["source"] = row.source
        scene["products"] = _scene_products(scene)
        return scene

    def _get_job(self, table: str, job_id: str) -> dict[str, Any] | None:
        model = _TABLE_MODELS[table]
        with self._sessions() as session:
            row = session.get(model, job_id)
            return dict(row.payload) if row is not None else None

    def _update_job(self, table: str, job_id: str, changes: dict[str, Any]) -> dict | None:
        model = _TABLE_MODELS[table]
        with self._sessions.begin() as session:
            row = session.get(model, job_id)
            if row is None:
                return None
            record = dict(row.payload)
            record.update(changes)
            record["updated_at"] = self._now()
            row.payload = record
            row.status = record["status"]
            row.updated_at = record["updated_at"]
            if hasattr(row, "idempotency_key"):
                row.idempotency_key = record.get("idempotency_key")
            return record

    def upsert_scenes(self, scenes: list[dict[str, Any]]) -> None:
        now = self._now()
        with self._sessions.begin() as session:
            for incoming in scenes:
                existing = session.get(SceneRow, incoming["id"])
                scene = {**(dict(existing.payload) if existing else {}), **incoming}
                if existing:
                    for key in ("readiness_status", "local_available_bands", "quality_metadata"):
                        if incoming.get(key) is None and existing.payload.get(key) is not None:
                            scene[key] = existing.payload[key]
                products = _scene_products(existing.payload if existing else {})
                for category, paths in _scene_products(scene).items():
                    products[category].update(paths)
                scene["products"] = products
                geometry = scene.get("geometry")
                geometry_value = None
                if geometry:
                    if self.engine.dialect.name == "postgresql":
                        from sqlalchemy import func

                        geometry_value = func.ST_SetSRID(
                            func.ST_GeomFromGeoJSON(json.dumps(geometry)),
                            4326,
                        )
                    else:
                        geometry_value = json.dumps(geometry).encode("utf-8")
                if existing is None:
                    existing = SceneRow(
                        id=scene["id"],
                        source=scene["source"],
                        payload=scene,
                        geometry=geometry_value,
                        acquired_at=scene.get("acquired_at"),
                        updated_at=now,
                    )
                    session.add(existing)
                else:
                    existing.source = scene["source"]
                    existing.payload = scene
                    existing.geometry = geometry_value
                    existing.acquired_at = scene.get("acquired_at")
                    existing.updated_at = now

    def count_scenes(self) -> int:
        with self._sessions() as session:
            return int(session.scalar(select(func.count()).select_from(SceneRow)) or 0)

    def list_scenes(self, limit: int = 100, offset: int = 0) -> list[dict[str, Any]]:
        with self._sessions() as session:
            rows = session.scalars(
                select(SceneRow)
                .order_by(SceneRow.acquired_at.desc().nullslast())
                .limit(limit)
                .offset(offset)
            ).all()
            return [self._scene_dict(row) for row in rows]

    def get_scene(self, scene_id: str) -> dict[str, Any] | None:
        with self._sessions() as session:
            row = session.get(SceneRow, scene_id)
            return self._scene_dict(row) if row is not None else None

    def _save_products(self, scene_id: str, category: str, paths: dict[str, str], replace: bool):
        if category not in PRODUCT_CATEGORIES:
            raise ValueError(f"Unsupported product category: {category}")
        with self._sessions.begin() as session:
            row = session.get(SceneRow, scene_id)
            if row is None:
                raise KeyError(f"Scene not found: {scene_id}")
            scene = dict(row.payload)
            products = _scene_products(scene)
            if replace:
                products[category] = dict(paths)
            else:
                products[category].update(paths)
            scene["products"] = products
            row.payload = scene
            row.updated_at = self._now()
            return self._scene_dict(row)

    def register_scene_products(self, scene_id: str, category: str, paths: dict[str, str]):
        return self._save_products(scene_id, category, paths, False)

    def set_scene_products(self, scene_id: str, category: str, paths: dict[str, str]):
        return self._save_products(scene_id, category, paths, True)

    def create_acquisition(
        self,
        scene_id: str,
        source: str,
        operation: str = "standard",
        requested_assets: list[str] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        now = self._now()
        record = {
            "id": str(uuid4()),
            "scene_id": scene_id,
            "status": "pending",
            "source": source,
            "operation": operation,
            "requested_assets": requested_assets or [],
            "idempotency_key": idempotency_key,
            "raw_directory": "",
            "prepared_path": None,
            "error": None,
            "created_at": now,
            "updated_at": now,
            "sha256": None,
            "attempt_count": 0,
            "lease_expires_at": None,
        }
        with self._sessions.begin() as session:
            session.add(
                AcquisitionRow(
                    id=record["id"],
                    scene_id=scene_id,
                    payload=record,
                    status=record["status"],
                    idempotency_key=idempotency_key,
                    updated_at=now,
                )
            )
        return record

    def get_acquisition(self, acquisition_id: str):
        return self._get_job("acquisitions", acquisition_id)

    def update_acquisition(self, acquisition_id: str, **changes: Any):
        return self._update_job("acquisitions", acquisition_id, changes)

    def find_acquisition_by_idempotency_key(self, key: str):
        return self._find_idempotent("acquisitions", key)

    def create_composite(
        self,
        scene_ids: list[str],
        start: str | None,
        end: str | None,
        idempotency_key: str | None = None,
    ):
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
            "idempotency_key": idempotency_key,
            "created_at": now,
            "updated_at": now,
            "attempt_count": 0,
            "lease_expires_at": None,
        }
        with self._sessions.begin() as session:
            session.add(
                CompositeRow(
                    id=record["id"],
                    payload=record,
                    status=record["status"],
                    idempotency_key=idempotency_key,
                    updated_at=now,
                )
            )
            session.flush()
            session.add_all(
                CompositeSceneRow(
                    composite_id=record["id"],
                    scene_id=scene_id,
                    ordinal=ordinal,
                )
                for ordinal, scene_id in enumerate(scene_ids)
            )
        return record

    def get_composite(self, composite_id: str):
        return self._get_job("composites", composite_id)

    def update_composite(self, composite_id: str, **changes: Any):
        return self._update_job("composites", composite_id, changes)

    def find_composite_by_idempotency_key(self, key: str):
        return self._find_idempotent("composites", key)

    def create_analysis(
        self,
        earlier_scene_id: str,
        later_scene_id: str,
        index_name: str,
        idempotency_key: str | None = None,
    ):
        now = self._now()
        record = {
            "id": str(uuid4()),
            "status": "pending",
            "earlier_scene_id": earlier_scene_id,
            "later_scene_id": later_scene_id,
            "index": index_name,
            "result": None,
            "error": None,
            "idempotency_key": idempotency_key,
            "created_at": now,
            "updated_at": now,
            "attempt_count": 0,
            "lease_expires_at": None,
        }
        with self._sessions.begin() as session:
            session.add(
                AnalysisRow(
                    id=record["id"],
                    earlier_scene_id=earlier_scene_id,
                    later_scene_id=later_scene_id,
                    index_name=index_name,
                    payload=record,
                    status=record["status"],
                    idempotency_key=idempotency_key,
                    updated_at=now,
                )
            )
        return record

    def get_analysis(self, analysis_id: str):
        return self._get_job("analyses", analysis_id)

    def update_analysis(self, analysis_id: str, **changes: Any):
        return self._update_job("analyses", analysis_id, changes)

    def find_analysis_by_idempotency_key(self, key: str):
        return self._find_idempotent("analyses", key)

    def _find_idempotent(self, table: str, key: str):
        model = _TABLE_MODELS[table]
        with self._sessions() as session:
            row = session.scalar(
                select(model)
                .where(model.idempotency_key == key)
                .order_by(model.updated_at.desc())
                .limit(1)
            )
            return dict(row.payload) if row is not None else None

    def claim_next_job(self, table: str):
        if table not in _TABLE_MODELS:
            raise ValueError(f"Unsupported job table: {table}")
        model = _TABLE_MODELS[table]
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            row = session.scalar(
                select(model)
                .where(model.status == "pending")
                .order_by(model.updated_at, model.id)
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if row is None:
                return None
            return self._claim_selected_job(row, now)

    def claim_job(self, table: str, job_id: str):
        if table not in _TABLE_MODELS:
            raise ValueError(f"Unsupported job table: {table}")
        model = _TABLE_MODELS[table]
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            row = session.scalar(
                select(model)
                .where(model.id == job_id, model.status == "pending")
                .with_for_update(skip_locked=True)
            )
            if row is None:
                return None
            return self._claim_selected_job(row, now)

    @staticmethod
    def _claim_selected_job(row, now: datetime) -> dict[str, Any]:
        record = dict(row.payload)
        record["status"] = "running"
        record["updated_at"] = now.isoformat()
        record["attempt_count"] = int(record.get("attempt_count") or 0) + 1
        record["lease_expires_at"] = (now + timedelta(seconds=300)).isoformat()
        row.payload = record
        row.status = "running"
        row.updated_at = record["updated_at"]
        return record

    def list_pending_jobs(self) -> list[tuple[str, str]]:
        pending = []
        with self._sessions() as session:
            for table, model in _TABLE_MODELS.items():
                rows = session.scalars(
                    select(model.id)
                    .where(model.status == "pending")
                    .order_by(model.updated_at, model.id)
                ).all()
                pending.extend((table, job_id) for job_id in rows)
        return pending

    def touch_job_lease(self, table: str, job_id: str) -> bool:
        if table not in _TABLE_MODELS:
            raise ValueError(f"Unsupported job table: {table}")
        model = _TABLE_MODELS[table]
        now = datetime.now(UTC)
        lease_expires_at = (now + timedelta(seconds=300)).isoformat()
        with self._sessions.begin() as session:
            row = session.scalar(
                select(model)
                .where(model.id == job_id, model.status == "running")
                .with_for_update()
            )
            if row is None:
                return False
            record = dict(row.payload)
            record["lease_expires_at"] = lease_expires_at
            record["updated_at"] = now.isoformat()
            row.payload = record
            row.updated_at = record["updated_at"]
        return True

    def requeue_expired_running_jobs(self, now: str | None = None) -> int:
        now_value = now or self._now()
        recovered = 0
        with self._sessions.begin() as session:
            for model in _TABLE_MODELS.values():
                rows = session.scalars(
                    select(model).where(model.status == "running").with_for_update()
                ).all()
                for row in rows:
                    record = dict(row.payload)
                    lease = record.get("lease_expires_at")
                    if lease and lease > now_value:
                        continue
                    record["status"] = "pending"
                    record["lease_expires_at"] = None
                    record["updated_at"] = now_value
                    row.payload = record
                    row.status = "pending"
                    row.updated_at = now_value
                    recovered += 1
        return recovered

    def record_job_retry(
        self,
        table: str,
        job_id: str,
        error: str,
        max_attempts: int = 3,
    ):
        record = self._get_job(table, job_id)
        if record is None:
            return None
        attempt = int(record.get("attempt_count") or 0)
        changes = {
            "attempt_count": attempt,
            "last_error": error,
            "lease_expires_at": None,
            "status": "pending" if attempt < max_attempts else "failed",
        }
        return self._update_job(table, job_id, changes)

    def cancel_job(self, table: str, job_id: str):
        record = self._get_job(table, job_id)
        if record is None or record["status"] in {"completed", "failed", "cancelled"}:
            return record
        return self._update_job(
            table,
            job_id,
            {"status": "cancelled", "lease_expires_at": None},
        )
