from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from app.acquisition.downloader import (
    REQUIRED_ASSETS,
    download_scene_assets,
    validate_scene_assets,
)
from app.api.routes.catalog import repository
from app.core.config import get_settings

router = APIRouter(prefix="/api/acquisitions", tags=["acquisitions"])
settings = get_settings()
ANGOLA_BBOX = (11.66847324400004, -18.039104, 24.087885635000077, -4.388063364999937)


class DownloadRequest(BaseModel):
    scene_id: str = Field(min_length=1)


def scene_intersects_angola(scene: dict) -> bool:
    bbox = scene.get("bbox")
    if not isinstance(bbox, list) or len(bbox) != 4:
        return False
    west, south, east, north = (float(value) for value in bbox)
    angola_west, angola_south, angola_east, angola_north = ANGOLA_BBOX
    return (
        west <= angola_east
        and east >= angola_west
        and south <= angola_north
        and north >= angola_south
    )


@router.post("/preview")
def preview_acquisition(request: DownloadRequest) -> dict:
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        return {
            "scene_id": request.scene_id,
            "status": "not-in-catalog",
            "download_required": True,
        }
    if not scene_intersects_angola(scene):
        raise HTTPException(status_code=403, detail="Scene does not intersect Angola")
    assets = {
        band: {
            "local_available": Path(path).is_file(),
            "local_path": path,
        }
        for band, path in (scene.get("assets") or {}).items()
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
        downloads, checksums = download_scene_assets(scene, scene_directory)
        validation = validate_scene_assets(downloads)
        repository.register_scene_products(
            scene_id,
            "original",
            downloads,
        )
        combined = hashlib.sha256()
        for asset_name in REQUIRED_ASSETS:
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


@router.post("/download")
def start_download(request: DownloadRequest, background_tasks: BackgroundTasks) -> dict:
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    if not scene_intersects_angola(scene):
        raise HTTPException(status_code=403, detail="Scene does not intersect Angola")
    acquisition = repository.create_acquisition(request.scene_id, scene["source"])
    local_assets = {
        band: str(path)
        for band, path in (scene.get("assets") or {}).items()
        if Path(str(path)).is_file()
    }
    if all(band in local_assets for band in REQUIRED_ASSETS):
        validation = validate_scene_assets(local_assets)
        repository.register_scene_products(
            request.scene_id,
            "original",
            {band: local_assets[band] for band in REQUIRED_ASSETS},
        )
        return repository.update_acquisition(
            acquisition["id"],
            status="completed",
            raw_directory=str(Path(local_assets["B02"]).parent),
            prepared_path=str(scene.get("local_directory") or ""),
            asset_paths={band: local_assets[band] for band in REQUIRED_ASSETS},
            validation=validation,
            error=None,
        )
    background_tasks.add_task(run_acquisition, acquisition["id"], request.scene_id)
    return acquisition


@router.get("/{acquisition_id}")
def get_acquisition(acquisition_id: str) -> dict:
    acquisition = repository.get_acquisition(acquisition_id)
    if acquisition is None:
        raise HTTPException(status_code=404, detail="Acquisition not found")
    return acquisition
