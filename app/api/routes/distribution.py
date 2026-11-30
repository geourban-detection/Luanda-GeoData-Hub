from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.api.routes.catalog import repository

router = APIRouter(prefix="/api/v1/catalog", tags=["distribution"])
satellite_router = APIRouter(prefix="/api/v1/satellite", tags=["satellite"])
ROOT = Path(__file__).resolve().parents[3]


def _existing_products(scene: dict[str, Any]) -> dict[str, dict[str, Path]]:
    products: dict[str, dict[str, Path]] = {}
    for category, entries in (scene.get("products") or {}).items():
        for name, value in (entries or {}).items():
            path = Path(value)
            if path.is_file():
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


def _satellite_product(scene: dict[str, Any]) -> dict[str, Any]:
    metadata = scene.get("satellite_metadata") or {}
    raw_platform = metadata.get("platform")
    mission = str(raw_platform).upper() if raw_platform else None
    tile_id = metadata.get("s2:mgrs_tile")
    if not tile_id and all(metadata.get(key) for key in ("mgrs:utm_zone", "mgrs:latitude_band", "mgrs:grid_square")):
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
        if geometry.get("type") != "MultiPolygon":
            break
    sizes = scene.get("asset_sizes") or {}
    byte_count = sum(size for size in sizes.values() if isinstance(size, (int, float)))
    collection = scene.get("collection")
    assets = _existing_products(scene)
    return {
        "id": scene["id"],
        "productName": scene.get("provider_item_id") or scene["id"],
        "mission": mission,
        "instrument": ", ".join(metadata.get("instruments") or []) or None,
        "tileId": tile_id,
        "acquisitionDate": scene.get("acquired_at"),
        "cloudCoverPercent": scene.get("cloud_cover"),
        "resolutionM": scene.get("resolution_m"),
        "processingLevel": collection,
        "orbitNumber": None,
        "relativeOrbit": metadata.get("sat:relative_orbit"),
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


@router.get("/scenes")
def list_distribution_scenes() -> dict:
    contracts = [_distribution_contract(scene) for scene in repository.list_scenes(limit=500)]
    return {"count": len(contracts), "scenes": contracts}


@satellite_router.get("/products")
def list_satellite_products(limit: int = 100) -> list[dict[str, Any]]:
    if not 1 <= limit <= 500:
        raise HTTPException(status_code=422, detail="limit must be between 1 and 500")
    scenes = repository.list_scenes(limit=limit)
    return [_satellite_product(scene) for scene in scenes]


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
    local = Path(path)
    if not local.is_file():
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
