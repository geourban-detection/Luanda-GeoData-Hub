from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse

from app.api.job_dispatch import dispatch_persisted_job
from app.api.routes.catalog import repository
from app.catalog.models import CompositeRequest
from app.catalog.scene_availability import validate_scene_for_display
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
            calibrations = {}
            metadata_path = (
                Path(scene["local_directory"]) / "metadata.json"
                if scene.get("local_directory")
                else None
            )
            metadata = {}
            if metadata_path and metadata_path.is_file():
                metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            scene_quantification = metadata.get("quantification_value")
            scene_offset = metadata.get("boa_add_offset")
            for band in ("B02", "B03", "B04"):
                band_metadata = (metadata.get("bands") or {}).get(band) or {}
                quantification = band_metadata.get(
                    "quantification_value",
                    scene_quantification,
                )
                offset = band_metadata.get("boa_add_offset", scene_offset)
                if quantification is not None:
                    quantification_float = float(quantification)
                    if quantification_float > 1:
                        calibrations[band] = (
                            1.0 / quantification_float,
                            (
                                0.0
                                if offset is None
                                else float(offset) / quantification_float
                            ),
                        )
                    else:
                        calibrations[band] = (
                            quantification_float,
                            0.0 if offset is None else float(offset),
                        )
            if calibrations:
                assets["calibrations"] = calibrations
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


@router.post("/composites", status_code=202)
def create_composite(
    request: CompositeRequest,
    response: Response,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
) -> dict:
    for scene_id in request.scene_ids:
        if repository.get_scene(scene_id) is None:
            raise HTTPException(status_code=404, detail=f"Scene not found: {scene_id}")
    if idempotency_key is not None:
        if not 1 <= len(idempotency_key) <= 128:
            raise HTTPException(status_code=422, detail="Idempotency-Key must be 1-128 characters")
        existing = repository.find_composite_by_idempotency_key(idempotency_key)
        if existing is not None:
            response.headers["Location"] = f"/api/imagery/composites/{existing['id']}"
            if existing["status"] == "pending":
                dispatch_persisted_job("composites", existing["id"])
            return existing
    record = repository.create_composite(
        request.scene_ids,
        request.start.isoformat() if request.start else None,
        request.end.isoformat() if request.end else None,
        idempotency_key=idempotency_key,
    )
    response.headers["Location"] = f"/api/imagery/composites/{record['id']}"
    dispatch_persisted_job("composites", record["id"])
    return record


@router.post("/composites/{composite_id}/cancel", status_code=202)
def cancel_composite(composite_id: str) -> dict:
    composite = repository.cancel_job("composites", composite_id)
    if composite is None:
        raise HTTPException(status_code=404, detail="Composite not found")
    return composite


@router.get("/composites/{composite_id}")
def get_composite(composite_id: str) -> dict:
    record = repository.get_composite(composite_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Composite not found")
    return record


@router.get("/scenes")
def list_imagery_scenes(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    scenes = repository.list_scenes(limit=limit, offset=offset)
    return {
        "count": len(scenes),
        "total": repository.count_scenes(),
        "limit": limit,
        "offset": offset,
        "scenes": scenes,
    }


@router.get("/scenes/available")
def list_available_imagery_scenes(
    limit: int = Query(500, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> dict:
    available = []
    unavailable = 0
    for scene in repository.list_scenes(limit=500, offset=offset):
        band_assets, _reason = validate_scene_for_display(scene)
        if band_assets is None:
            unavailable += 1
            continue
        available.append(
            {
                **scene,
                "assets": {
                    band: asset["path"] for band, asset in band_assets.items()
                },
                "available_bands": list(band_assets),
            }
        )
    return {
        "count": min(len(available), limit),
        "unavailable_count": unavailable,
        "scenes": available[:limit],
    }


@router.get("/scenes/{scene_id}")
def get_imagery_scene(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    return scene


@router.get("/scenes/{scene_id}/assets")
def get_imagery_assets(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    assets = {}
    for band, path in (scene.get("assets") or {}).items():
        local_path = Path(path)
        assets[band] = {
            "band": band,
            "remote_available": bool(path),
            "local_available": local_path.is_file(),
            "local_path": str(local_path) if local_path.is_file() else None,
        }
    return {"scene_id": scene_id, "assets": assets}


@router.get("/scenes/{scene_id}/metadata")
def get_imagery_metadata(scene_id: str) -> dict:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    band_assets, _reason = validate_scene_for_display(scene)
    directory = scene.get("local_directory")
    metadata_path = (
        Path(directory) / "metadata.json"
        if directory
        else None
    )
    if metadata_path and metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    else:
        metadata = {}
    metadata.setdefault("scene_id", scene["id"])
    metadata.setdefault("provider", scene.get("source"))
    metadata.setdefault("provider_name", scene.get("source_name"))
    metadata.setdefault("datetime", scene.get("acquired_at"))
    metadata.setdefault("processing_baseline", scene.get("processing_baseline"))
    metadata.setdefault("collection", scene.get("collection"))
    metadata.setdefault("platform", "Sentinel-2")
    metadata.setdefault("aoi", scene.get("aoi"))
    if not metadata.get("aoi"):
        aoi_path = settings.data_dir / "geourban" / "aoi-central-luanda-pilot.geojson"
        if aoi_path.is_file():
            feature_collection = json.loads(aoi_path.read_text(encoding="utf-8"))
            features = feature_collection.get("features") or []
            if features:
                metadata["aoi"] = features[0]
    if not metadata.get("bands") and band_assets:
        metadata["bands"] = {
            band: {
                "crs": scene.get("crs"),
                "resolution": [20, 20] if band == "SCL" else [10, 10],
                "validated": True,
            }
            for band in band_assets
        }
    return metadata


@router.get("/scenes/{scene_id}/bands/{band}")
def get_imagery_band(scene_id: str, band: str) -> FileResponse:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    band = band.upper()
    products = scene.get("products") or {}
    local_products = (
        products.get("original") or {},
        products.get("clipped") or {},
        products.get("masked") or {},
        products.get("cogs") or {},
    )
    asset_path = next(
        (category[band] for category in local_products if category.get(band)),
        (scene.get("assets") or {}).get(band, ""),
    )
    path = Path(asset_path)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Local band not available")
    return FileResponse(path, media_type="image/tiff")


@router.get("/scenes/{scene_id}/preview")
def get_imagery_preview(scene_id: str) -> FileResponse:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    products = scene.get("products") or {}
    preview_path = (products.get("previews") or {}).get("rgb")
    directory = scene.get("local_directory")
    preview = Path(preview_path) if preview_path else (
        Path(directory) / "preview.png" if directory else None
    )
    if preview is None:
        raise HTTPException(status_code=404, detail="Local preview not available")
    if not preview.is_file():
        raise HTTPException(status_code=404, detail="Local preview not available")
    return FileResponse(preview, media_type="image/png")
