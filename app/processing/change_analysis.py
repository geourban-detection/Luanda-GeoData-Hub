from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import rasterio

from app.processing.harmonization import validate_common_grid

ROOT = Path(__file__).resolve().parents[2]
INDEX_FORMULAS = {
    "ndvi": {
        "formula": "(B08 - B04) / (B08 + B04)",
        "description": "Normalized Difference Vegetation Index",
        "interpretation": (
            "Positive delta means NDVI increased; it is not by itself proof of a "
            "land-cover transition."
        ),
        "bands": ("B08", "B04"),
    },
    "ndbi": {
        "formula": "(B11 - B08) / (B11 + B08)",
        "description": "Normalized Difference Built-up Index",
        "interpretation": (
            "Positive delta indicates a stronger built-up spectral proxy, not a "
            "verified new building or urban transition."
        ),
        "bands": ("B11", "B08"),
    },
}


def calculate_index(index_name: str, band_values: dict[str, np.ndarray]) -> np.ndarray:
    if index_name not in INDEX_FORMULAS:
        raise ValueError(f"Unsupported index: {index_name}")
    first_band, second_band = INDEX_FORMULAS[index_name]["bands"]
    first = np.asarray(band_values[first_band], dtype=np.float32)
    second = np.asarray(band_values[second_band], dtype=np.float32)
    denominator = first + second
    result = np.full(first.shape, np.nan, dtype=np.float32)
    valid = np.isfinite(first) & np.isfinite(second) & (np.abs(denominator) > 1e-6)
    np.divide(first - second, denominator, out=result, where=valid)
    return result


def _local_path(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute():
        return ROOT / path
    if path.is_file():
        return path
    parts = path.parts
    data_index = next((index for index, part in enumerate(parts) if part == "data"), None)
    return ROOT.joinpath(*parts[data_index:]) if data_index is not None else path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _scene_band_path(scene: dict[str, Any], band: str) -> Path:
    record = ((scene.get("harmonization") or {}).get("bands") or {}).get(band)
    if not record or not record.get("path"):
        raise ValueError(f"Scene {scene['id']} has no harmonized {band} band")
    path = _local_path(record["path"])
    if not path.is_file():
        raise ValueError(f"Harmonized raster is missing: {scene['id']} {band}")
    return path


def _read(scene: dict[str, Any], band: str) -> tuple[np.ndarray, Path]:
    path = _scene_band_path(scene, band)
    with rasterio.open(path) as source:
        values = source.read(1).astype(np.float32)
        if source.nodata is not None:
            values[values == source.nodata] = np.nan
    return values, path


def _summary(values: np.ndarray, pixel_area_m2: float) -> dict[str, Any]:
    finite = values[np.isfinite(values)]
    if not finite.size:
        raise ValueError("There are no valid pixels shared by the two scenes")
    positive = int(np.count_nonzero(finite > 0))
    negative = int(np.count_nonzero(finite < 0))
    return {
        "valid_pixel_count": int(finite.size),
        "mean_delta": float(np.mean(finite, dtype=np.float64)),
        "median_delta": float(np.median(finite)),
        "p05_delta": float(np.percentile(finite, 5)),
        "p95_delta": float(np.percentile(finite, 95)),
        "minimum_delta": float(np.min(finite)),
        "maximum_delta": float(np.max(finite)),
        "positive_delta_pixel_count": positive,
        "negative_delta_pixel_count": negative,
        "positive_delta_area_km2": positive * pixel_area_m2 / 1_000_000,
        "negative_delta_area_km2": negative * pixel_area_m2 / 1_000_000,
    }


def run_change_analysis(
    earlier_scene: dict[str, Any],
    later_scene: dict[str, Any],
    index_name: str,
    destination_directory: Path,
    analysis_id: str | None = None,
) -> dict[str, Any]:
    if index_name not in INDEX_FORMULAS:
        raise ValueError(f"Unsupported index: {index_name}")
    if earlier_scene["id"] == later_scene["id"]:
        raise ValueError("Earlier and later scenes must be different")

    bands = INDEX_FORMULAS[index_name]["bands"]
    earlier_paths = {band: _scene_band_path(earlier_scene, band) for band in bands}
    later_paths = {band: _scene_band_path(later_scene, band) for band in bands}
    earlier_quality = _local_path(earlier_scene["harmonization"]["quality_mask"]["path"])
    later_quality = _local_path(later_scene["harmonization"]["quality_mask"]["path"])
    grid_paths = {
        **{f"earlier_{band}": path for band, path in earlier_paths.items()},
        "earlier_quality": earlier_quality,
        **{f"later_{band}": path for band, path in later_paths.items()},
        "later_quality": later_quality,
    }
    grid = validate_common_grid(grid_paths)

    earlier_values = {
        band: _read(earlier_scene, band)[0] for band in bands
    }
    later_values = {band: _read(later_scene, band)[0] for band in bands}
    with rasterio.open(earlier_quality) as source:
        earlier_mask = source.read(1)
    with rasterio.open(later_quality) as source:
        later_mask = source.read(1)
    earlier_index = calculate_index(index_name, earlier_values)
    later_index = calculate_index(index_name, later_values)
    valid = (
        (earlier_mask == 6)
        & (later_mask == 6)
        & np.isfinite(earlier_index)
        & np.isfinite(later_index)
    )
    delta = np.full(earlier_index.shape, np.nan, dtype=np.float32)
    delta[valid] = later_index[valid] - earlier_index[valid]

    destination_directory.mkdir(parents=True, exist_ok=True)
    source_reference = earlier_paths[bands[0]]
    raster_path = destination_directory / f"{index_name}_delta.tif"
    cog_path = destination_directory / f"{index_name}_delta_cog.tif"
    with rasterio.open(source_reference) as reference:
        profile = reference.profile.copy()
    profile.update(
        driver="GTiff",
        count=1,
        dtype="float32",
        nodata=float("nan"),
        compress="DEFLATE",
    )
    with rasterio.open(raster_path, "w", **profile) as output:
        output.write(delta, 1)
        output.update_tags(
            INDEX=index_name.upper(),
            FORMULA=INDEX_FORMULAS[index_name]["formula"],
            EARLIER_SCENE=earlier_scene["id"],
            LATER_SCENE=later_scene["id"],
            VALID_MASK="SCL quality_mask == 6 in both scenes",
            DIFFERENCE="later minus earlier",
            PROCESSING_VERSION="spectral-index-change-v1",
        )

    from rio_cogeo.cogeo import cog_translate, cog_validate

    cog_translate(
        str(raster_path),
        str(cog_path),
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
    cog_valid, cog_errors, cog_warnings = cog_validate(str(cog_path), quiet=True)
    if not cog_valid or cog_errors or cog_warnings:
        raise ValueError(f"Change result is not a valid COG: {cog_errors} {cog_warnings}")

    with rasterio.open(cog_path) as output:
        pixel_area_m2 = abs(output.transform.a * output.transform.e)
    summary = _summary(delta, pixel_area_m2)
    summary["valid_pixel_fraction"] = summary["valid_pixel_count"] / delta.size
    summary["excluded_pixel_count"] = int(delta.size - summary["valid_pixel_count"])
    try:
        relative_raster = cog_path.relative_to(ROOT).as_posix()
    except ValueError:
        relative_raster = cog_path.as_posix()
    audit = {
        "analysis_id": analysis_id or str(uuid4()),
        "created_at": datetime.now(UTC).isoformat(),
        "processing_version": "spectral-index-change-v1",
        "index": index_name,
        "index_description": INDEX_FORMULAS[index_name]["description"],
        "formula": INDEX_FORMULAS[index_name]["formula"],
        "difference": "later minus earlier",
        "interpretation_limit": INDEX_FORMULAS[index_name]["interpretation"],
        "earlier_scene": {
            "scene_id": earlier_scene["id"],
            "datetime": earlier_scene["acquired_at"],
            "processing_baseline": (earlier_scene.get("satellite_metadata") or {}).get(
                "s2:processing_baseline"
            ),
        },
        "later_scene": {
            "scene_id": later_scene["id"],
            "datetime": later_scene["acquired_at"],
            "processing_baseline": (later_scene.get("satellite_metadata") or {}).get(
                "s2:processing_baseline"
            ),
        },
        "grid": {
            "crs": grid["crs"].to_string(),
            "width": grid["width"],
            "height": grid["height"],
            "transform": list(grid["transform"]),
            "resolution_m": grid["resolution"],
        },
        "spatial_harmonization": "10 m common grid; bilinear reflectance resampling",
        "quality_policy": "retain only pixels where SCL-derived quality_mask == 6 in both dates",
        "summary": summary,
        "raster": {
            "path": relative_raster,
            "sha256": _sha256(cog_path),
            "cog_valid": cog_valid,
            "cog_errors": cog_errors,
            "cog_warnings": cog_warnings,
        },
    }
    audit_path = destination_directory / "audit.json"
    audit_path.write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        audit["audit_path"] = audit_path.relative_to(ROOT).as_posix()
    except ValueError:
        audit["audit_path"] = audit_path.as_posix()
    return audit
