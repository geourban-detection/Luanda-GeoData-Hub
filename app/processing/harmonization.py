from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

ANALYSIS_BANDS = ("B02", "B03", "B04", "B08", "B11")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_aligned_raster(
    source_path: Path,
    destination: Path,
    reference: dict[str, Any],
    *,
    resampling: Resampling,
    dtype: str,
    nodata: int | float,
    tags: dict[str, str],
) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_path) as source:
        profile = source.profile.copy()
        profile.update(
            driver="GTiff",
            width=reference["width"],
            height=reference["height"],
            transform=reference["transform"],
            crs=reference["crs"],
            count=1,
            dtype=dtype,
            nodata=nodata,
            compress="DEFLATE",
        )
        fill = np.nan if dtype == "float32" else nodata
        aligned = np.full(
            (reference["height"], reference["width"]), fill, dtype=dtype
        )
        reproject(
            source=rasterio.band(source, 1),
            destination=aligned,
            src_transform=source.transform,
            src_crs=source.crs,
            src_nodata=source.nodata,
            dst_transform=reference["transform"],
            dst_crs=reference["crs"],
            dst_nodata=nodata,
            resampling=resampling,
            init_dest_nodata=True,
        )
        with rasterio.open(destination, "w", **profile) as output:
            output.write(aligned, 1)
            output.update_tags(**{**source.tags(), **tags})


def _as_cog(source: Path, destination: Path) -> dict[str, Any]:
    from rio_cogeo.cogeo import cog_translate, cog_validate

    cog_translate(
        str(source),
        str(destination),
        {
            "driver": "GTiff",
            "compress": "DEFLATE",
            "blockxsize": 512,
            "blockysize": 512,
            "tiled": True,
        },
        indexes=[1],
        nodata=None,
        use_cog_driver=True,
        quiet=True,
    )
    valid, errors, warnings = cog_validate(str(destination), quiet=True)
    if not valid or errors or warnings:
        raise ValueError(f"Invalid harmonized COG {destination}: {errors} {warnings}")
    return {
        "path": destination.as_posix(),
        "sha256": _sha256(destination),
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
    }


def validate_common_grid(paths: dict[str, Path]) -> dict[str, Any]:
    if not paths:
        raise ValueError("At least one raster is required")
    reference_path = next(iter(paths.values()))
    with rasterio.open(reference_path) as reference_source:
        reference = {
            "crs": reference_source.crs,
            "transform": reference_source.transform,
            "width": reference_source.width,
            "height": reference_source.height,
            "resolution": [abs(value) for value in reference_source.res],
        }
    for name, path in paths.items():
        with rasterio.open(path) as dataset:
            candidate = {
                "crs": dataset.crs,
                "transform": dataset.transform,
                "width": dataset.width,
                "height": dataset.height,
                "resolution": [abs(value) for value in dataset.res],
            }
        if candidate != reference:
            raise ValueError(f"Raster {name} does not match the common grid")
    if reference["resolution"] != [10.0, 10.0]:
        raise ValueError("The common analysis grid must be 10 m")
    return reference


def harmonize_scene(
    *,
    scene_id: str,
    reference_scene_id: str,
    band_paths: dict[str, Path],
    quality_path: Path,
    reference_path: Path,
    destination_dir: Path,
) -> dict[str, Any]:
    """Put selected reflectance bands and categorical SCL quality on one 10 m grid."""
    with rasterio.open(reference_path) as reference_source:
        reference = {
            "width": reference_source.width,
            "height": reference_source.height,
            "transform": reference_source.transform,
            "crs": reference_source.crs,
            "resolution": [abs(value) for value in reference_source.res],
        }
    if reference["resolution"] != [10.0, 10.0]:
        raise ValueError("The common analysis grid must be 10 m")

    result: dict[str, Any] = {
        "scene_id": scene_id,
        "grid": {
            "crs": str(reference["crs"]),
            "width": reference["width"],
            "height": reference["height"],
            "transform": list(reference["transform"]),
            "resolution_m": reference["resolution"],
            "reference_scene": reference_scene_id,
        },
        "resampling": {"reflectance": "bilinear", "quality_mask": "nearest"},
        "bands": {},
    }
    for band in ANALYSIS_BANDS:
        source_path = band_paths.get(band)
        if source_path is None or not source_path.is_file():
            continue
        with rasterio.open(source_path) as source:
            source_resolution = [abs(value) for value in source.res]
        aligned_path = destination_dir / f"{band}_10m_aligned.tif"
        _write_aligned_raster(
            source_path,
            aligned_path,
            reference,
            resampling=Resampling.bilinear,
            dtype="float32",
            nodata=float("nan"),
            tags={
                "SCENE_ID": scene_id,
                "BAND": band,
                "SOURCE_RESOLUTION_M": str(source_resolution),
                "TARGET_RESOLUTION_M": "10",
                "RESAMPLING": "bilinear",
                "COMMON_GRID_REFERENCE": result["grid"]["reference_scene"],
            },
        )
        cog_path = destination_dir / f"{band}_10m_aligned_cog.tif"
        cog = _as_cog(aligned_path, cog_path)
        cog["path"] = cog_path.as_posix()
        cog["source_resolution_m"] = source_resolution
        result["bands"][band] = cog

    quality_aligned = destination_dir / "quality_10m_aligned.tif"
    _write_aligned_raster(
        quality_path,
        quality_aligned,
        reference,
        resampling=Resampling.nearest,
        dtype="uint8",
        nodata=0,
        tags={
            "SCENE_ID": scene_id,
            "SOURCE": "SCL-derived quality_mask",
            "RESAMPLING": "nearest",
            "VALID_CLASS_VALUE": "6",
            "COMMON_GRID_REFERENCE": result["grid"]["reference_scene"],
        },
    )
    quality_cog = destination_dir / "quality_10m_aligned_cog.tif"
    result["quality_mask"] = _as_cog(quality_aligned, quality_cog)
    result["quality_mask"]["path"] = quality_cog.as_posix()
    result["status"] = "completed"
    return result
