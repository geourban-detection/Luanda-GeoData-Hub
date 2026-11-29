from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.api.routes.catalog import repository
from app.core.config import get_settings

router = APIRouter(prefix="/api/v1/catalog", tags=["distribution"])
settings = get_settings()
ROOT = Path(__file__).resolve().parents[3]


def _relative_asset(path: str) -> str:
    local = Path(path)
    try:
        return local.resolve().relative_to(ROOT.resolve()).as_posix()
    except ValueError:
        return local.name


@router.get("/scenes")
def list_distribution_scenes() -> dict:
    scenes = repository.list_scenes(limit=500)
    contracts = []
    for scene in scenes:
        contracts.append(
            {
                "scene_id": scene["id"],
                "product_id": scene["id"],
                "product_type": "surface_reflectance",
                "processing_baseline": scene.get("processing_baseline"),
                "datetime": scene.get("acquired_at"),
                "crs": scene.get("crs"),
                "spatial_resolution": scene.get("spatial_resolution"),
                "available_bands": scene.get("available_bands")
                or list((scene.get("assets") or {}).keys()),
                "missing_bands": scene.get("missing_bands") or [],
                "assets": scene.get("products") or {},
                "quality_metadata": scene.get("quality_metadata") or {},
                "provenance": {
                    "source": scene.get("source"),
                    "provider_item_id": scene.get("provider_item_id"),
                    "processing_version": scene.get("processing_version"),
                },
                "processing_version": scene.get("processing_version"),
                "validation_status": "validated" if scene.get("quality_metadata") else "pending",
                "readiness_status": scene.get("readiness_status", "discovered"),
            }
        )
    return {"count": len(contracts), "scenes": contracts}


@router.get("/scenes/{scene_id}")
def get_distribution_scene(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return {
        "scene_id": scene["id"],
        "product_id": scene["id"],
        "product_type": "surface_reflectance",
        "processing_baseline": scene.get("processing_baseline"),
        "datetime": scene.get("acquired_at"),
        "crs": scene.get("crs"),
        "spatial_resolution": scene.get("spatial_resolution"),
        "available_bands": scene.get("available_bands")
        or list((scene.get("assets") or {}).keys()),
        "missing_bands": scene.get("missing_bands") or [],
        "assets": scene.get("products") or {},
        "quality_metadata": scene.get("quality_metadata") or {},
        "provenance": {
            "source": scene.get("source"),
            "provider_item_id": scene.get("provider_item_id"),
            "processing_version": scene.get("processing_version"),
        },
        "processing_version": scene.get("processing_version"),
        "validation_status": "validated" if scene.get("quality_metadata") else "pending",
        "readiness_status": scene.get("readiness_status", "discovered"),
    }


@router.get("/scenes/{scene_id}/assets")
def get_distribution_assets(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    assets = {}
    for category, entries in (scene.get("products") or {}).items():
        for name, path in (entries or {}).items():
            local = Path(path)
            if local.is_file():
                assets[f"{category}:{name}"] = {
                    "href": f"/api/v1/catalog/scenes/{scene_id}/assets/{category}/{name}",
                    "relative_path": _relative_asset(path),
                    "bytes": local.stat().st_size,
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
    return {
        "scene_id": scene_id,
        "quality_metadata": scene.get("quality_metadata") or {},
        "validation_status": "validated" if scene.get("quality_metadata") else "pending",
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
