from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def read_clipped_asset(
    href: str,
    aoi_geometry: dict,
    destination: Path,
    scene_metadata: dict[str, Any],
) -> dict[str, Any]:
    unsig_href = urlunsplit((*urlsplit(scene_metadata["source_href"])[:3], "", ""))
    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MAX_RETRY="3",
        GDAL_HTTP_RETRY_DELAY="1",
    ):
        with rasterio.open(href) as source:
            projected = transform_geom(
                "EPSG:4326",
                source.crs,
                aoi_geometry,
            )
            clipped, transform = mask(
                source,
                [projected],
                crop=True,
                filled=True,
            )
            profile = source.profile.copy()
            profile.update(
                driver="GTiff",
                height=clipped.shape[1],
                width=clipped.shape[2],
                transform=transform,
                compress="deflate",
            )

    with rasterio.open(destination, "w", **profile) as target:
        target.write(clipped)
        target.update_tags(
            scene_id=scene_metadata["scene_id"],
            source_provider=scene_metadata["provider"],
            source_asset=scene_metadata["asset_name"],
            source_href=unsig_href,
            aoi_id=scene_metadata["aoi_id"],
            processing_baseline=str(
                scene_metadata.get("processing_baseline") or ""
            ),
            radiometric_transform="none",
        )

    raster_bands = scene_metadata.get("raster_bands") or []
    quantification = scene_metadata.get("quantification_value")
    boa_offset = scene_metadata.get("boa_add_offset")
    if raster_bands and isinstance(raster_bands, list):
        first_band = raster_bands[0]
        if isinstance(first_band, dict):
            quantification = first_band.get("scale") or quantification
            boa_offset = first_band.get("offset") or boa_offset

    return {
        "path": str(destination),
        "bytes": destination.stat().st_size,
        "sha256": sha256(destination),
        "crs": str(profile["crs"]),
        "width": profile["width"],
        "height": profile["height"],
        "resolution": [
            abs(profile["transform"].a),
            abs(profile["transform"].e),
        ],
        "dtype": str(profile["dtype"]),
        "nodata": profile.get("nodata"),
        "count": profile["count"],
        "source_asset": scene_metadata["asset_name"],
        "source_href": unsig_href,
        "radiometric_transform": "none",
        "processing_baseline": scene_metadata.get("processing_baseline"),
        "quantification_value": quantification,
        "boa_add_offset": boa_offset,
    }
