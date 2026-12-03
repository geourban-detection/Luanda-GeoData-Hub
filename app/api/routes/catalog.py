from __future__ import annotations

import logging
import math
from datetime import date

import requests
from fastapi import APIRouter, HTTPException, Query

from app.catalog.repository import create_catalog_repository
from app.core.config import get_settings
from app.providers.earth_search import search_sentinel2

router = APIRouter(prefix="/api", tags=["catalog"])
logger = logging.getLogger(__name__)
settings = get_settings()
repository = create_catalog_repository(settings)


def _parse_bbox(value: str | None) -> list[float]:
    if value is None:
        return [12.9, -9.3, 13.8, -8.7]
    try:
        coordinates = [float(part.strip()) for part in value.split(",")]
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="bbox must contain four numeric coordinates: west,south,east,north",
        ) from exc
    if len(coordinates) != 4 or not all(map(math.isfinite, coordinates)):
        raise HTTPException(
            status_code=422,
            detail="bbox must contain four finite coordinates: west,south,east,north",
        )
    west, south, east, north = coordinates
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise HTTPException(
            status_code=422,
            detail="bbox coordinates must be ordered and within longitude/latitude limits",
        )
    return coordinates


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
    search_bbox = _parse_bbox(bbox)
    try:
        scenes = search_sentinel2(start, end, search_bbox, cloud_max, limit)
    except requests.RequestException as exc:
        logger.exception("Earth Search request failed")
        raise HTTPException(
            status_code=502,
            detail="Earth Search is unavailable; try again later",
        ) from exc
    repository.upsert_scenes(scenes)
    return {"count": len(scenes), "source": "earth-search", "scenes": scenes}


@router.get("/catalog/datasets")
def list_datasets(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    scenes = repository.list_scenes(limit=limit, offset=offset)
    return {
        "count": len(scenes),
        "total": repository.count_scenes(),
        "limit": limit,
        "offset": offset,
        "datasets": scenes,
    }


@router.get("/catalog/datasets/{dataset_id}")
def get_dataset(dataset_id: str) -> dict:
    scene = repository.get_scene(dataset_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Dataset not found")
    return {"dataset": scene}
