from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings
from app.providers.earth_search import search_sentinel2

router = APIRouter(prefix="/api", tags=["catalog"])
settings = get_settings()
repository = CatalogRepository(settings.catalog_data_dir / "hub_catalog.sqlite3")
ANGOLA_BBOX = [11.66847324400004, -18.039104, 24.087885635000077, -4.388063364999937]


@router.get("/providers")
def providers() -> dict:
    return {
        "sources": [
            {
                "id": "earth-search",
                "name": "Element84 Earth Search",
                "enabled": True,
                "collection": "sentinel-2-c1-l2a",
            }
        ],
        "earth_engine": {"enabled": False, "optional": True},
    }


@router.get("/catalog/search")
def catalog_search(
    start: date = Query(...),
    end: date = Query(...),
    cloud_max: float = Query(60, ge=0, le=100),
    limit: int = Query(100, ge=1, le=200),
    bbox: str | None = Query(None, description="west,south,east,north"),
) -> dict:
    if start > end:
        raise HTTPException(status_code=422, detail="start must not be after end")
    if start > date.today() or end > date.today():
        raise HTTPException(status_code=422, detail="dates cannot be in the future")
    try:
        search_bbox = (
            [float(value) for value in bbox.split(",")]
            if bbox
            else ANGOLA_BBOX
        )
    except (AttributeError, ValueError):
        raise HTTPException(status_code=422, detail="bbox must be west,south,east,north")
    if len(search_bbox) != 4:
        raise HTTPException(status_code=422, detail="bbox must contain four coordinates")
    try:
        scenes = search_sentinel2(start, end, search_bbox, cloud_max, limit)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Earth Search unavailable: {exc}") from exc
    repository.upsert_scenes(scenes)
    return {"count": len(scenes), "source": "earth-search", "scenes": scenes}


@router.get("/catalog/datasets")
def list_datasets(limit: int = Query(100, ge=1, le=500)) -> dict:
    scenes = repository.list_scenes(limit)
    return {"count": len(scenes), "datasets": scenes}


@router.get("/catalog/datasets/{dataset_id}")
def get_dataset(dataset_id: str) -> dict:
    scene = repository.get_scene(dataset_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"dataset": scene}
