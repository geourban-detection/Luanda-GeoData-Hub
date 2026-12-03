from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Header, HTTPException, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, model_validator

from app.api.job_dispatch import dispatch_persisted_job
from app.api.routes.catalog import repository
from app.core.config import get_settings
from app.processing.change_analysis import run_change_analysis

router = APIRouter(prefix="/api/v1/analysis", tags=["analysis"])
settings = get_settings()
ROOT = Path(__file__).resolve().parents[3]


class ChangeAnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    earlier_scene_id: str
    later_scene_id: str
    index: Literal["ndvi", "ndbi"]

    @model_validator(mode="after")
    def distinct_scenes(self) -> ChangeAnalysisRequest:
        if self.earlier_scene_id == self.later_scene_id:
            raise ValueError("earlier_scene_id and later_scene_id must differ")
        return self


def _resolve_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        return ROOT / path
    if path.is_file():
        return path
    parts = path.parts
    data_index = next((index for index, part in enumerate(parts) if part == "data"), None)
    return ROOT.joinpath(*parts[data_index:]) if data_index is not None else path


def _scene_ready_for_analysis(scene: dict[str, Any], index_name: str) -> bool:
    harmonization = scene.get("harmonization") or {}
    if harmonization.get("status") != "completed":
        return False
    required = ("B08", "B04") if index_name == "ndvi" else ("B11", "B08")
    bands = harmonization.get("bands") or {}
    if not all(band in bands for band in required):
        return False
    quality_path = (harmonization.get("quality_mask") or {}).get("path")
    return bool(quality_path and _resolve_path(quality_path).is_file()) and all(
        _resolve_path(bands[band]["path"]).is_file() for band in required
    )


def _public_record(record: dict[str, Any]) -> dict[str, Any]:
    result = {
        key: record.get(key)
        for key in (
            "id",
            "status",
            "earlier_scene_id",
            "later_scene_id",
            "index",
            "created_at",
            "updated_at",
        )
    }
    if record.get("status") == "completed" and record.get("result"):
        audit = record["result"]
        result["result"] = {
            key: audit[key]
            for key in (
                "index_description",
                "formula",
                "difference",
                "interpretation_limit",
                "earlier_scene",
                "later_scene",
                "grid",
                "spatial_harmonization",
                "quality_policy",
                "summary",
                "raster",
            )
            if key in audit
        }
        result["result"]["raster"] = {
            "href": f"/api/v1/analysis/changes/{record['id']}/raster",
            "sha256": audit["raster"]["sha256"],
            "cog_valid": audit["raster"]["cog_valid"],
        }
        result["audit_href"] = f"/api/v1/analysis/changes/{record['id']}/audit"
    elif record.get("status") == "failed":
        result["error"] = "Analysis failed; inspect server logs for details."
    return result


@router.post("/changes", status_code=202)
def create_change_analysis(
    request: ChangeAnalysisRequest,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict[str, Any]:
    earlier = repository.get_scene(request.earlier_scene_id)
    later = repository.get_scene(request.later_scene_id)
    if earlier is None or later is None:
        raise HTTPException(status_code=404, detail="One or both scenes were not found")
    if not _scene_ready_for_analysis(earlier, request.index) or not _scene_ready_for_analysis(
        later, request.index
    ):
        raise HTTPException(
            status_code=409,
            detail="Both scenes need validated common-grid index bands and SCL quality masks",
        )
    earlier_date = date.fromisoformat(earlier["acquired_date"])
    later_date = date.fromisoformat(later["acquired_date"])
    if earlier_date >= later_date:
        raise HTTPException(status_code=422, detail="The later scene must have a later date")
    if idempotency_key is not None:
        if not 1 <= len(idempotency_key) <= 128:
            raise HTTPException(status_code=422, detail="Idempotency-Key must be 1-128 characters")
        existing = repository.find_analysis_by_idempotency_key(idempotency_key)
        if existing is not None:
            public = _public_record(existing)
            public["status_href"] = f"/api/v1/analysis/changes/{existing['id']}"
            response.headers["Location"] = public["status_href"]
            if existing["status"] == "pending":
                dispatch_persisted_job("analyses", existing["id"])
            return public
    record = repository.create_analysis(
        request.earlier_scene_id,
        request.later_scene_id,
        request.index,
        idempotency_key,
    )
    public = _public_record(record)
    public["status_href"] = f"/api/v1/analysis/changes/{record['id']}"
    response.headers["Location"] = public["status_href"]
    dispatch_persisted_job("analyses", record["id"])
    return public


def run_analysis_job(analysis_id: str) -> None:
    record = repository.get_analysis(analysis_id)
    if record is None:
        return
    try:
        earlier = repository.get_scene(record["earlier_scene_id"])
        later = repository.get_scene(record["later_scene_id"])
        if earlier is None or later is None:
            raise ValueError("An input scene is no longer in the catalog")
        destination = (
            settings.derived_data_dir / "spectral-index-changes" / analysis_id
        )
        result = run_change_analysis(
            earlier,
            later,
            record["index"],
            destination,
            analysis_id=analysis_id,
        )
        repository.update_analysis(
            analysis_id,
            status="completed",
            result=result,
            error=None,
        )
    except Exception:
        repository.update_analysis(
            analysis_id,
            status="failed",
            error="Analysis failed; inspect server logs for details.",
        )
        raise


@router.post("/changes/{analysis_id}/cancel", status_code=202)
def cancel_change_analysis(analysis_id: str) -> dict[str, Any]:
    record = repository.cancel_job("analyses", analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return _public_record(record)


@router.get("/changes/{analysis_id}")
def get_change_analysis(analysis_id: str) -> dict[str, Any]:
    record = repository.get_analysis(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    return _public_record(record)


@router.get("/changes/{analysis_id}/raster")
def get_change_analysis_raster(analysis_id: str) -> FileResponse:
    record = repository.get_analysis(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if record.get("status") != "completed" or not record.get("result"):
        raise HTTPException(status_code=409, detail="Analysis result is not ready")
    path = _resolve_path(record["result"]["raster"]["path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Analysis raster is missing")
    return FileResponse(path, media_type="image/tiff", filename=path.name)


@router.get("/changes/{analysis_id}/audit")
def get_change_analysis_audit(analysis_id: str) -> dict[str, Any]:
    record = repository.get_analysis(analysis_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Analysis not found")
    if record.get("status") != "completed" or not record.get("result"):
        raise HTTPException(status_code=409, detail="Analysis audit is not ready")
    path = _resolve_path(record["result"]["audit_path"])
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Analysis audit is missing")
    return json.loads(path.read_text(encoding="utf-8"))
