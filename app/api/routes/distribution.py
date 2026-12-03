from __future__ import annotations

import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import requests
from fastapi import APIRouter, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.api.routes.catalog import _parse_bbox, repository
from app.core.config import get_settings
from app.providers.earth_search import search_sentinel2

router = APIRouter(prefix="/api/v1/catalog", tags=["distribution"])
satellite_router = APIRouter(prefix="/api/v1/satellite", tags=["satellite"])
ROOT = Path(__file__).resolve().parents[3]
logger = logging.getLogger(__name__)


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _approved_product_path(value: str) -> Path | None:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = ROOT / candidate
    elif not candidate.exists():
        parts = candidate.parts
        data_index = next(
            (index for index, part in enumerate(parts) if part == "data"),
            None,
        )
        if data_index is not None:
            candidate = ROOT.joinpath(*parts[data_index:])

    resolved = candidate.resolve()
    settings = get_settings()
    allowed_roots = {
        ROOT / "data",
        settings.data_dir,
        settings.raw_data_dir,
        settings.processed_data_dir,
        settings.composites_data_dir,
        settings.derived_data_dir,
    }
    excluded_roots = {
        ROOT / "data" / "catalog",
        ROOT / "data" / "cache",
        ROOT / "data" / "temporary",
        settings.data_dir / "catalog",
        settings.data_dir / "cache",
        settings.data_dir / "temporary",
        settings.catalog_data_dir,
        settings.cache_data_dir,
        settings.temporary_data_dir,
    }
    is_allowed = any(
        _is_relative_to(resolved, root.resolve())
        for root in allowed_roots
    ) and not any(
        _is_relative_to(resolved, root.resolve())
        for root in excluded_roots
    )
    if not is_allowed:
        if candidate.exists() or candidate.is_symlink():
            raise HTTPException(
                status_code=500,
                detail="Catalog contains an asset outside approved data directories",
            )
        return None
    if not resolved.is_file():
        return None
    return resolved


def _existing_products(scene: dict[str, Any]) -> dict[str, dict[str, Path]]:
    products: dict[str, dict[str, Path]] = {}
    for category, entries in (scene.get("products") or {}).items():
        for name, value in (entries or {}).items():
            if not isinstance(value, str):
                raise HTTPException(
                    status_code=500,
                    detail="Catalog contains an invalid asset path",
                )
            path = _approved_product_path(value)
            if path is not None:
                products.setdefault(category, {})[name] = path
    return products


def _asset_href(scene_id: str, category: str, name: str) -> str:
    return f"/api/v1/catalog/scenes/{scene_id}/assets/{category}/{name}"


def _distribution_contract(scene: dict[str, Any]) -> dict[str, Any]:
    scene_id = scene["id"]
    products = _existing_products(scene)
    assets = {
        category: {
            name: {"href": _asset_href(scene_id, category, name), "bytes": path.stat().st_size}
            for name, path in entries.items()
        }
        for category, entries in products.items()
    }
    quality = scene.get("quality_metadata") or {}
    validation_status = quality.get("validation_status", "pending")
    return {
        "scene_id": scene_id,
        "product_id": scene_id,
        "product_type": scene.get("product_type") or scene.get("collection") or "source_scene",
        "processing_baseline": scene.get("processing_baseline"),
        "datetime": scene.get("acquired_at"),
        "crs": scene.get("crs"),
        "spatial_resolution": scene.get("spatial_resolution"),
        "available_bands": scene.get("available_bands") or list((scene.get("assets") or {}).keys()),
        "missing_bands": scene.get("missing_bands") or [],
        "assets": assets,
        "quality_metadata": quality,
        "provenance": {
            "source": scene.get("source"),
            "provider_item_id": scene.get("provider_item_id"),
            "processing_version": scene.get("processing_version"),
        },
        "processing_version": scene.get("processing_version"),
        "validation_status": validation_status,
        "readiness_status": scene.get("readiness_status", "discovered"),
    }


def _satellite_product(scene: dict[str, Any]) -> dict[str, Any]:
    metadata = scene.get("satellite_metadata") or {}
    raw_platform = metadata.get("platform")
    mission = str(raw_platform).upper() if raw_platform else None
    tile_id = metadata.get("s2:mgrs_tile")
    tile_keys = ("mgrs:utm_zone", "mgrs:latitude_band", "mgrs:grid_square")
    if not tile_id and all(metadata.get(key) for key in tile_keys):
        tile_id = (
            f"T{metadata['mgrs:utm_zone']}"
            f"{metadata['mgrs:latitude_band']}"
            f"{metadata['mgrs:grid_square']}"
        )
    geometry = scene.get("geometry") or {}
    footprint = []
    for polygon in geometry.get("coordinates") or []:
        rings = polygon if geometry.get("type") == "MultiPolygon" else [polygon]
        for ring in rings[:1]:
            footprint.extend([[point[0], point[1]] for point in ring if len(point) >= 2])
        break
    sizes = scene.get("asset_sizes") or {}
    byte_count = sum(size for size in sizes.values() if isinstance(size, (int, float)))
    collection = scene.get("collection")
    assets = _existing_products(scene)
    instruments = metadata.get("instruments") or []
    instrument = ", ".join(instruments) if isinstance(instruments, list) else str(instruments)
    return {
        "id": scene["id"],
        "productName": scene.get("provider_item_id") or scene["id"],
        "mission": mission,
        "instrument": instrument or None,
        "tileId": tile_id,
        "acquisitionDate": scene.get("acquired_at"),
        "cloudCoverPercent": scene.get("cloud_cover"),
        "resolutionM": scene.get("resolution_m"),
        "processingLevel": collection,
        "orbitNumber": None,
        "relativeOrbit": str(metadata["sat:relative_orbit"])
        if metadata.get("sat:relative_orbit") is not None
        else None,
        "footprintCoordinates": footprint or None,
        "sunElevationDeg": metadata.get("view:sun_elevation"),
        "dataQuality": (scene.get("quality_metadata") or {}).get("validation_status"),
        "downloadSizeMb": round(byte_count / (1024 * 1024), 2) if byte_count else None,
        "assets": {
            category: {
                name: {"href": _asset_href(scene["id"], category, name)}
                for name in entries
            }
            for category, entries in assets.items()
        },
        "readinessStatus": scene.get("readiness_status", "discovered"),
    }


@router.get("/scenes")
def list_distribution_scenes(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    try:
        scenes = repository.list_scenes(limit=limit, offset=offset)
    except TypeError:
        scenes = repository.list_scenes(limit=limit)
    contracts = [_distribution_contract(scene) for scene in scenes]
    return {
        "count": len(contracts),
        "total": (
            repository.count_scenes()
            if hasattr(repository, "count_scenes")
            else len(contracts)
        ),
        "limit": limit,
        "offset": offset,
        "scenes": contracts,
    }


@satellite_router.get("/products")
def list_satellite_products(
    response: Response,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    try:
        scenes = repository.list_scenes(limit=limit, offset=offset)
    except TypeError:
        scenes = repository.list_scenes(limit=limit)
    response.headers["X-Pagination-Limit"] = str(limit)
    response.headers["X-Pagination-Offset"] = str(offset)
    if hasattr(repository, "count_scenes"):
        response.headers["X-Total-Count"] = str(repository.count_scenes())
    return [_satellite_product(scene) for scene in scenes]


@satellite_router.get("/search")
def search_satellite_products(
    start: date,
    end: date,
    cloud_max: float = Query(60, ge=0, le=100),
    limit: int = Query(100, ge=1, le=200),
    bbox: str | None = Query(None, description="west,south,east,north"),
) -> dict[str, Any]:
    if start > end:
        raise HTTPException(status_code=422, detail="start must not be after end")
    if end > date.today():
        raise HTTPException(status_code=422, detail="dates cannot be in the future")
    try:
        scenes = search_sentinel2(start, end, _parse_bbox(bbox), cloud_max, limit)
    except requests.RequestException as exc:
        logger.exception("Earth Search request failed")
        raise HTTPException(
            status_code=502,
            detail="Earth Search is unavailable; try again later",
        ) from exc
    repository.upsert_scenes(scenes)
    return {
        "count": len(scenes),
        "source": "earth-search",
        "products": [_satellite_product(scene) for scene in scenes],
    }


@router.get("/scenes/{scene_id}")
def get_distribution_scene(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return _distribution_contract(scene)


@router.get("/scenes/{scene_id}/assets")
def get_distribution_assets(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    assets = {}
    for category, entries in _existing_products(scene).items():
        for name, path in entries.items():
            assets[f"{category}:{name}"] = {
                "href": _asset_href(scene_id, category, name),
                "bytes": path.stat().st_size,
            }
    return {"scene_id": scene_id, "assets": assets}


@router.get("/scenes/{scene_id}/assets/{category}/{name}")
def download_distribution_asset(scene_id: str, category: str, name: str) -> FileResponse:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    path = ((scene.get("products") or {}).get(category) or {}).get(name)
    if not path:
        raise HTTPException(status_code=404, detail="Asset not found")
    local = _existing_products(scene).get(category, {}).get(name)
    if local is None:
        raise HTTPException(status_code=404, detail="Local asset not found")
    media_type = "image/png" if local.suffix.lower() == ".png" else "image/tiff"
    if local.suffix.lower() == ".gpkg":
        media_type = "application/geopackage+sqlite3"
    return FileResponse(local, media_type=media_type)


@router.get("/scenes/{scene_id}/quality")
def get_distribution_quality(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    quality = scene.get("quality_metadata") or {}
    return {
        "scene_id": scene_id,
        "quality_metadata": quality,
        "validation_status": quality.get("validation_status", "pending"),
        "readiness_status": scene.get("readiness_status", "discovered"),
    }


@router.get("/hydrography")
def list_hydrography() -> dict:
    report_path = ROOT / "docs" / "geourban_pilot_hydrography.json"
    if not report_path.is_file():
        return {"count": 0, "datasets": []}
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return {"count": 1, "datasets": [{"dataset_id": "geourban-pilot-waterways", **report}]}


@router.get("/hydrography/{dataset_id}")
def get_hydrography(dataset_id: str) -> dict:
    if dataset_id != "geourban-pilot-waterways":
        raise HTTPException(status_code=404, detail="Hydrography dataset not found")
    report_path = ROOT / "docs" / "geourban_pilot_hydrography.json"
    if not report_path.is_file():
        raise HTTPException(status_code=404, detail="Hydrography report not found")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    return {"dataset_id": dataset_id, **report}
