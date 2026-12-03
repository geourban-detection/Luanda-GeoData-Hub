from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Header, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from app.acquisition.downloader import (
    download_scene_assets,
    required_assets_for_operation,
    validate_scene_assets,
)
from app.api.job_dispatch import dispatch_persisted_job
from app.api.routes.catalog import repository
from app.core.config import get_settings

router = APIRouter(prefix="/api/acquisitions", tags=["acquisitions"])
settings = get_settings()


class DownloadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scene_id: str = Field(min_length=1)
    operation: Literal["rgb", "ndvi", "ndbi", "composite", "standard"] = "standard"


AUTHORIZED_PILOT_SCENE_IDS = {
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
    "earth-search:S2A_T33LUL_20210525T092806_L2A",
    "earth-search:S2B_T33LUL_20230907T093116_L2A",
    "earth-search:S2B_T33LUL_20240802T092157_L2A",
}


def _scene_local_assets(scene: dict) -> dict[str, str]:
    local_assets: dict[str, str] = {}
    for category in ("original", "clipped", "masked", "cogs"):
        for band, path in ((scene.get("products") or {}).get(category) or {}).items():
            if Path(str(path)).is_file():
                local_assets.setdefault(band, str(path))
    for band, path in (scene.get("assets") or {}).items():
        if Path(str(path)).is_file():
            local_assets.setdefault(band, str(path))
    return local_assets


@router.post("/preview")
def preview_acquisition(request: DownloadRequest) -> dict:
    if request.scene_id not in AUTHORIZED_PILOT_SCENE_IDS:
        raise HTTPException(
            status_code=403,
            detail="Only authorized pilot scenes can be acquired",
        )
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        return {
            "scene_id": request.scene_id,
            "status": "not-in-catalog",
            "download_required": True,
        }
    asset_names = required_assets_for_operation(request.operation)
    scene_local_assets = _scene_local_assets(scene) if scene is not None else {}
    assets = {
        band: {
            "local_available": band in scene_local_assets,
            "local_path": scene_local_assets.get(band),
        }
        for band in asset_names
    }
    return {
        "scene_id": request.scene_id,
        "status": "preview",
        "download_required": not all(
            item["local_available"] for item in assets.values()
        ),
        "assets": assets,
    }


@router.post("/search")
def search_acquisitions(
    start: date = Query(...),
    end: date = Query(...),
    cloud_max: float = Query(60, ge=0, le=100),
    limit: int = Query(100, ge=1, le=200),
) -> dict:
    from app.api.routes.catalog import catalog_search

    return catalog_search(
        start=start,
        end=end,
        cloud_max=cloud_max,
        limit=limit,
        bbox=None,
    )


def run_acquisition(acquisition_id: str, scene_id: str) -> None:
    scene = repository.get_scene(scene_id)
    if scene is None:
        repository.update_acquisition(acquisition_id, status="failed", error="Scene not found")
        return
    acquisition = repository.get_acquisition(acquisition_id)
    operation = (acquisition or {}).get("operation", "standard")
    asset_names = required_assets_for_operation(operation)
    scene_directory = (
        settings.raw_data_dir
        / "satellite"
        / "sentinel-2"
        / scene["acquired_date"]
    )
    repository.update_acquisition(
        acquisition_id,
        status="running",
        raw_directory=str(scene_directory),
    )
    try:
        downloads, checksums = download_scene_assets(
            scene,
            scene_directory,
            asset_names,
        )
        validation = validate_scene_assets(downloads, asset_names)
        repository.register_scene_products(
            scene_id,
            "original",
            downloads,
        )
        combined = hashlib.sha256()
        for asset_name in asset_names:
            combined.update(checksums[asset_name].encode("ascii"))
        repository.update_acquisition(
            acquisition_id,
            status="completed",
            raw_directory=str(scene_directory),
            sha256=combined.hexdigest(),
            asset_paths=downloads,
            asset_sha256=checksums,
            validation=validation,
            manifest_path=str(scene_directory / "manifest.json"),
        )
    except Exception as exc:
        repository.update_acquisition(
            acquisition_id,
            status="failed",
            raw_directory=str(scene_directory),
            error=str(exc),
        )


@router.post("/download", status_code=202)
def start_download(
    request: DownloadRequest,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict:
    if request.scene_id not in AUTHORIZED_PILOT_SCENE_IDS:
        raise HTTPException(
            status_code=403,
            detail="Only authorized pilot scenes can be acquired",
        )
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    if idempotency_key is not None:
        if not 1 <= len(idempotency_key) <= 128:
            raise HTTPException(status_code=422, detail="Idempotency-Key must be 1-128 characters")
        existing = repository.find_acquisition_by_idempotency_key(idempotency_key)
        if existing is not None:
            response.headers["Location"] = f"/api/acquisitions/{existing['id']}"
            if existing["status"] == "pending":
                dispatch_persisted_job("acquisitions", existing["id"])
            return existing
    asset_names = required_assets_for_operation(request.operation)
    acquisition = repository.create_acquisition(
        request.scene_id,
        scene["source"],
        operation=request.operation,
        requested_assets=list(asset_names),
        idempotency_key=idempotency_key,
    )
    local_assets = _scene_local_assets(scene)
    if all(band in local_assets for band in asset_names):
        validation = validate_scene_assets(local_assets, asset_names)
        repository.register_scene_products(
            request.scene_id,
            "original",
            {band: local_assets[band] for band in asset_names},
        )
        first_asset = next(iter(asset_names))
        acquisition = repository.update_acquisition(
            acquisition["id"],
            status="completed",
            raw_directory=str(Path(local_assets[first_asset]).parent),
            prepared_path=str(scene.get("local_directory") or ""),
            asset_paths={band: local_assets[band] for band in asset_names},
            validation=validation,
            error=None,
        )
        response.headers["Location"] = f"/api/acquisitions/{acquisition['id']}"
        dispatch_persisted_job("acquisitions", acquisition["id"])
        return acquisition
    response.headers["Location"] = f"/api/acquisitions/{acquisition['id']}"
    return acquisition


@router.post("/{acquisition_id}/cancel", status_code=202)
def cancel_acquisition(acquisition_id: str) -> dict:
    acquisition = repository.cancel_job("acquisitions", acquisition_id)
    if acquisition is None:
        raise HTTPException(status_code=404, detail="Acquisition not found")
    return acquisition


@router.get("/{acquisition_id}")
def get_acquisition(acquisition_id: str) -> dict:
    acquisition = repository.get_acquisition(acquisition_id)
    if acquisition is None:
        raise HTTPException(status_code=404, detail="Acquisition not found")
    return acquisition
