from __future__ import annotations

import hashlib
from datetime import date
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from pydantic import BaseModel, Field

from app.acquisition.downloader import download_scene_assets
from app.api.routes.catalog import repository
from app.core.config import get_settings

router = APIRouter(prefix="/api/acquisitions", tags=["acquisitions"])
settings = get_settings()


class DownloadRequest(BaseModel):
    scene_id: str = Field(min_length=1)


AUTHORIZED_PILOT_SCENE_IDS = {
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
}


@router.post("/preview")
def preview_acquisition(request: DownloadRequest) -> dict:
    if request.scene_id not in AUTHORIZED_PILOT_SCENE_IDS:
        raise HTTPException(
            status_code=403,
            detail="Only the two authorized pilot scenes can be acquired",
        )
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        return {
            "scene_id": request.scene_id,
            "status": "not-in-catalog",
            "download_required": True,
        }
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
        combined = hashlib.sha256()
        for asset_path in downloads.values():
            digest = hashlib.sha256(Path(asset_path).read_bytes()).hexdigest()
            combined.update(digest.encode("ascii"))
        repository.update_acquisition(
            acquisition_id,
            status="completed",
            raw_directory=str(scene_directory),
            sha256=combined.hexdigest(),
        )
    except Exception as exc:
        repository.update_acquisition(acquisition_id, status="failed", error=str(exc))


@router.post("/download")
def start_download(request: DownloadRequest, background_tasks: BackgroundTasks) -> dict:
    if request.scene_id not in AUTHORIZED_PILOT_SCENE_IDS:
        raise HTTPException(
            status_code=403,
            detail="Only the two authorized pilot scenes can be acquired",
        )
    scene = repository.get_scene(request.scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    acquisition = repository.create_acquisition(request.scene_id, scene["source"])
    existing_assets = {
        band: Path(path).is_file()
        for band, path in (scene.get("assets") or {}).items()
    }
    if existing_assets and all(existing_assets.values()):
        return repository.update_acquisition(
            acquisition["id"],
            status="completed",
            raw_directory=str(scene.get("local_directory") or ""),
            prepared_path=str(scene.get("local_directory") or ""),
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
