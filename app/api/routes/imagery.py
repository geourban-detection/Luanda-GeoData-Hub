from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException

from app.api.routes.catalog import repository
from app.catalog.models import CompositeRequest
from app.core.config import get_settings
from app.processing.composites import make_multitemporal_rgb

router = APIRouter(prefix="/api/imagery", tags=["imagery"])
settings = get_settings()


def run_composite(composite_id: str, scene_ids: list[str]) -> None:
    repository.update_composite(composite_id, status="running")
    try:
        records = []
        provenance = {}
        for scene_id in scene_ids:
            scene = repository.get_scene(scene_id)
            if scene is None:
                raise ValueError(f"Scene not found: {scene_id}")
            raw_directory = (
                settings.raw_data_dir
                / "satellite"
                / "sentinel-2"
                / scene["acquired_date"]
            )
            assets = {
                name: str(raw_directory / f"{scene['provider_item_id']}-{name}.tif")
                for name in ("B02", "B03", "B04", "SCL")
            }
            if not all(Path(asset).is_file() for asset in assets.values()):
                raise ValueError(
                    f"Scene {scene_id} has not been downloaded. "
                    "Call POST /api/acquisitions/download first."
                )
            records.append(assets)
            provenance[scene_id] = scene["acquired_at"]
        destination = settings.composites_data_dir / f"{composite_id}.tif"
        result = make_multitemporal_rgb(records, destination)
        repository.update_composite(
            composite_id,
            status="completed",
            path=result["path"],
            provenance=provenance,
        )
    except Exception as exc:
        repository.update_composite(composite_id, status="failed", error=str(exc))


@router.post("/composites")
def create_composite(request: CompositeRequest, background_tasks: BackgroundTasks) -> dict:
    for scene_id in request.scene_ids:
        if repository.get_scene(scene_id) is None:
            raise HTTPException(status_code=404, detail=f"Scene not found: {scene_id}")
    record = repository.create_composite(
        request.scene_ids,
        request.start.isoformat() if request.start else None,
        request.end.isoformat() if request.end else None,
    )
    background_tasks.add_task(run_composite, record["id"], request.scene_ids)
    return record


@router.get("/composites/{composite_id}")
def get_composite(composite_id: str) -> dict:
    record = repository.get_composite(composite_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Composite not found")
    return record


@router.get("/scenes")
def list_imagery_scenes(limit: int = 100) -> dict:
    scenes = repository.list_scenes(limit)
    return {"count": len(scenes), "scenes": scenes}
