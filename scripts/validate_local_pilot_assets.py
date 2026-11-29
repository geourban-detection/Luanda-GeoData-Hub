from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import geopandas as gpd
from rasterio.enums import Resampling
from rasterio.warp import reproject
from rio_cogeo.cogeo import cog_validate


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "pilot_assets_scientific_validation.json"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def profile(path: Path) -> dict[str, Any]:
    with rasterio.open(path) as ds:
        return {
            "path": str(path),
            "sha256": sha256(path),
            "driver": ds.driver,
            "crs": ds.crs.to_string() if ds.crs else None,
            "width": ds.width,
            "height": ds.height,
            "count": ds.count,
            "dtype": ds.dtypes[0],
            "nodata": ds.nodata,
            "bounds": list(ds.bounds),
            "transform": list(ds.transform)[:6],
            "block_shapes": ds.block_shapes,
            "overviews": ds.overviews(1),
        }


def stats_int(values: np.ndarray) -> dict[str, Any]:
    values = values.astype(np.int64).ravel()
    if values.size == 0:
        return {"count": 0}
    unique, counts = np.unique(values, return_counts=True)
    return {
        "count": int(values.size),
        "minimum": int(unique.min()),
        "maximum": int(unique.max()),
        "mean": float(values.mean()),
        "class_counts": {str(int(k)): int(v) for k, v in zip(unique, counts)},
    }


def stats_float(values: np.ndarray) -> dict[str, Any]:
    finite = values[np.isfinite(values)]
    if finite.size == 0:
        return {"count": 0, "finite_count": 0, "nan_count": int(values.size)}
    result = {
        "count": int(values.size),
        "finite_count": int(finite.size),
        "nan_count": int(values.size - finite.size),
        "nodata_fraction": float((values.size - finite.size) / values.size),
        "negative_fraction": float((finite < 0).mean()),
        "above_one_fraction": float((finite > 1).mean()),
        "minimum": float(finite.min()),
        "maximum": float(finite.max()),
        "mean": float(finite.mean()),
        "percentiles": {
            str(p): float(v)
            for p, v in zip((0, 1, 2, 5, 25, 50, 75, 95, 98, 99, 100),
                             np.percentile(finite, (0, 1, 2, 5, 25, 50, 75, 95, 98, 99, 100)))
        },
    }
    return result


def scl_masks(scl: np.ndarray) -> dict[str, np.ndarray]:
    valid_data = ~np.isin(scl, (0,))
    cloud = np.isin(scl, (8, 9, 10))
    shadow = np.isin(scl, (3,))
    water = np.isin(scl, (6,))
    uncertain = np.isin(scl, (2, 7))
    invalid = np.isin(scl, (0, 1, 7,))
    invalid |= cloud | shadow
    quality = np.zeros(scl.shape, dtype=np.uint8)
    quality[invalid] = 1
    quality[cloud] = 2
    quality[shadow] = 3
    quality[water] = 4
    quality[uncertain] = 5
    quality[valid_data & ~invalid] = 6
    return {
        "valid_data_mask": valid_data.astype(np.uint8),
        "cloud_mask": cloud.astype(np.uint8),
        "cloud_shadow_mask": shadow.astype(np.uint8),
        "invalid_pixel_mask": invalid.astype(np.uint8),
        "water_mask": water.astype(np.uint8),
        "uncertain_pixel_mask": uncertain.astype(np.uint8),
        "quality_mask": quality,
    }


def fractions(masks: dict[str, np.ndarray]) -> dict[str, float]:
    return {name: float(mask.mean()) for name, mask in masks.items()}


def arrays_equal(left: np.ndarray, right: np.ndarray) -> bool:
    if left.shape != right.shape:
        return False
    if np.issubdtype(left.dtype, np.floating) or np.issubdtype(right.dtype, np.floating):
        return bool(np.allclose(left, right, equal_nan=True, rtol=0, atol=1e-7))
    return bool(np.array_equal(left, right))


def validate_cog(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"path": str(path), "sha256": sha256(path)}
    try:
        valid, errors, warnings = cog_validate(str(path), quiet=True)
        result.update({"valid": bool(valid), "errors": list(errors), "warnings": list(warnings)})
    except Exception as exc:
        result.update({"valid": False, "errors": [f"{type(exc).__name__}: {exc}"], "warnings": []})
    return result


def validate_phase3_scene(scene_dir: Path) -> dict[str, Any]:
    raw_dir = scene_dir / "raw"
    phase3 = scene_dir / "phase3"
    metadata = json.loads((scene_dir / "metadata.json").read_text(encoding="utf-8"))
    result: dict[str, Any] = {
        "scene_id": metadata["scene_id"],
        "scene_directory": str(scene_dir),
        "raw": {},
        "radiometry": {},
        "scl": {},
        "phase3_cog_validation": {},
        "defects": [],
    }

    band_profiles: dict[str, dict] = {}
    for band in ("B02", "B03", "B04", "B08"):
        raw_path = raw_dir / f"{band}.tif"
        band_profiles[band] = profile(raw_path)
        with rasterio.open(raw_path) as ds:
            dn = ds.read(1)
        result["raw"][band] = stats_int(dn)
        result["raw"][band]["profile"] = band_profiles[band]

        quantification = int(metadata.get("quantification_value", 10000))
        offset = metadata.get("boa_add_offset")
        reflectance = dn.astype(np.float32)
        if offset is not None:
            reflectance = (reflectance + np.float32(offset)) / np.float32(quantification)
        else:
            reflectance /= np.float32(quantification)
        with rasterio.open(raw_path) as ds:
            nodata = ds.nodata
        if nodata is not None:
            reflectance = np.where(dn == nodata, np.nan, reflectance)

        phase_reflectance = phase3 / "reflectance" / f"{band}_reflectance.tif"
        phase_cog = phase3 / "cogs" / f"{band}_reflectance.tif"
        with rasterio.open(phase_reflectance) as ds:
            stored_reflectance = ds.read(1)
        exact = arrays_equal(reflectance, stored_reflectance)
        result["radiometry"][band] = {
            "quantification_value": quantification,
            "boa_add_offset": offset,
            "recomputed": stats_float(reflectance),
            "phase3": stats_float(stored_reflectance),
            "pixels_match_phase3": exact,
            "phase3_reflectance_profile": profile(phase_reflectance),
        }
        if not exact:
            result["defects"].append(f"{band}: recomputed reflectance differs from phase3 reflectance")
        cog_record = validate_cog(phase_cog)
        with rasterio.open(phase_cog) as ds:
            cog_data = ds.read(1)
        cog_record["pixels_match_phase3"] = arrays_equal(stored_reflectance, cog_data)
        if not cog_record["pixels_match_phase3"]:
            result["defects"].append(f"{band}: phase3 COG pixels differ from reflectance raster")
        result["phase3_cog_validation"][band] = cog_record

    scl_path = raw_dir / "SCL.tif"
    result["raw"]["SCL"] = profile(scl_path)
    with rasterio.open(scl_path) as ds:
        native_scl = ds.read(1)
    native_masks = scl_masks(native_scl)
    result["scl"]["native_profile"] = profile(scl_path)
    result["scl"]["native_class_counts"] = stats_int(native_scl)["class_counts"]
    result["scl"]["native_fractions"] = {
        name: float(mask.mean()) for name, mask in native_masks.items()
    }

    reference = phase3 / "reflectance" / "B02_reflectance.tif"
    with rasterio.open(reference) as ds:
        aligned = np.zeros((ds.height, ds.width), dtype=np.uint8)
        dst_transform = ds.transform
        dst_crs = ds.crs
    with rasterio.open(scl_path) as ds:
        reproject(
            source=rasterio.band(ds, 1),
            destination=aligned,
            src_transform=ds.transform,
            src_crs=ds.crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
    aligned_masks = scl_masks(aligned)
    result["scl"]["aligned_profile"] = profile(phase3 / "quality" / "SCL_aligned.tif") if (phase3 / "quality" / "SCL_aligned.tif").exists() else None
    result["scl"]["aligned_class_counts"] = stats_int(aligned)["class_counts"]
    result["scl"]["aligned_fractions"] = fractions(aligned_masks)

    aligned_path = phase3 / "quality" / "SCL_aligned.tif"
    if aligned_path.exists():
        with rasterio.open(aligned_path) as ds:
            stored_aligned = ds.read(1)
        result["scl"]["stored_aligned_pixels_match_recomputation"] = arrays_equal(aligned, stored_aligned)
        if not arrays_equal(aligned, stored_aligned):
            result["defects"].append("SCL: aligned pixels differ from recomputation")
    else:
        result["defects"].append("SCL_aligned.tif is missing")

    for name, recomputed in aligned_masks.items():
        phase_mask = phase3 / "quality" / f"{name}.tif"
        cog_mask = phase3 / "cogs" / f"{name}.tif"
        if not phase_mask.exists():
            result["defects"].append(f"{name}: phase3 quality raster missing")
            continue
        with rasterio.open(phase_mask) as ds:
            stored = ds.read(1)
        match = arrays_equal(recomputed, stored)
        if not match:
            result["defects"].append(f"{name}: recomputed mask differs from phase3 raster")
        cog_record = validate_cog(cog_mask)
        with rasterio.open(cog_mask) as ds:
            cog_data = ds.read(1)
        cog_record["pixels_match_phase3"] = arrays_equal(stored, cog_data)
        if not cog_record["pixels_match_phase3"]:
            result["defects"].append(f"{name}: COG pixels differ from phase3 mask")
        result["phase3_cog_validation"][name] = cog_record
        result["phase3_cog_validation"][name]["phase3_pixels_match_recomputation"] = match

    result["ready_partial"] = not result["defects"]
    return result


def validate_pilot_rgb_and_prepared(scene_dir: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"scene_directory": str(scene_dir), "raster_profiles": {}, "cog_validation": {}, "defects": []}
    for path in sorted(scene_dir.glob("*")):
        if path.suffix.lower() not in (".tif", ".png"):
            continue
        if path.suffix.lower() == ".tif":
            result["raster_profiles"][path.name] = profile(path)
            result["cog_validation"][path.name] = validate_cog(path)
    return result


def validate_gpkg(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {"path": str(path), "sha256": sha256(path), "defects": []}
    uri = f"file:{path.as_posix()}?mode=ro"
    try:
        con = sqlite3.connect(uri, uri=True)
        con.row_factory = sqlite3.Row
        result["integrity_check"] = con.execute("PRAGMA integrity_check").fetchone()[0]
        result["quick_check"] = con.execute("PRAGMA quick_check").fetchone()[0]
        tables = [row["table_name"] for row in con.execute(
            "SELECT table_name FROM gpkg_contents WHERE data_type='features'"
        ).fetchall()]
        result["feature_tables"] = {}
        for table in tables:
            safe = table.replace('"', '""')
            count = con.execute(f'SELECT COUNT(*) FROM "{safe}"').fetchone()[0]
            table_result: dict[str, Any] = {"feature_count": count}
            geom_rows = con.execute(
                "SELECT column_name, srs_id, geometry_type_name FROM gpkg_geometry_columns WHERE table_name=?",
                (table,),
            ).fetchall()
            table_result["geometry_columns"] = [dict(row) for row in geom_rows]
            crs_rows = []
            for geom in geom_rows:
                crs_rows += [dict(row) for row in con.execute(
                    "SELECT srs_id, srs_name, organization, organization_coordsys_id FROM gpkg_spatial_ref_sys WHERE srs_id=?",
                    (geom["srs_id"],),
                ).fetchall()]
            table_result["spatial_references"] = crs_rows
            result["feature_tables"][table] = table_result
        con.close()
    except Exception as exc:
        result["defects"].append(f"{type(exc).__name__}: {exc}")
        return result

    try:
        frame = gpd.read_file(path)
        geometries = frame.geometry
        result["geometry_validation"] = {
            "feature_count": int(len(frame)),
            "crs": str(frame.crs) if frame.crs else None,
            "empty_geometry_count": int(geometries.is_empty.sum()),
            "invalid_geometry_count": int((~geometries.is_valid).sum()),
            "null_geometry_count": int(geometries.isna().sum()),
            "bounds": [float(v) for v in geometries.total_bounds],
        }
        if result["geometry_validation"]["invalid_geometry_count"] or result["geometry_validation"]["empty_geometry_count"]:
            result["defects"].append("GeoPackage contains empty or invalid geometries")
    except Exception as exc:
        result["defects"].append(f"geometry-read-error: {type(exc).__name__}: {exc}")
    return result


def main() -> None:
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "root": str(ROOT),
        "mode": "read_only_original_assets_write_report_only",
        "phase3_scenes": [],
        "pilot_prepared_scenes": [],
        "hydrography": [],
        "defects": [],
    }

    phase3_roots = [
        ROOT / "data/geourban/imagery/sentinel2/2020/S2A_T33LUL_20200719T092922_L2A",
        ROOT / "data/geourban/imagery/sentinel2/2022/S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
    ]
    for scene_dir in phase3_roots:
        scene_report = validate_phase3_scene(scene_dir)
        report["phase3_scenes"].append(scene_report)
        report["defects"].extend(f"{scene_report['scene_id']}: {d}" for d in scene_report["defects"])

    pilot_roots = [
        ROOT / "data/pilot/raw/2015/S2A_MSIL2A_20150805T091006_R050_T33LUL_20210411T181959",
        ROOT / "data/pilot/raw/2026/S2B_T33LUL_20260822T092511_L2A",
    ]
    prepared_roots = [
        ROOT / "data/pilot/prepared/2015",
        ROOT / "data/pilot/prepared/2026",
    ]
    cog_paths = [
        ROOT / "data/pilot/cog/2015-RGB-cog.tif",
        ROOT / "data/pilot/cog/2026-RGB-cog.tif",
    ]

    for raw_dir, prepared_dir, cog_path in zip(pilot_roots, prepared_roots, cog_paths):
        year = raw_dir.parent.name
        pilot_report = {"year": year, "raw": {}, "prepared": validate_pilot_rgb_and_prepared(prepared_dir)}
        scl_path = raw_dir / "SCL.tif"
        with rasterio.open(scl_path) as ds:
            scl = ds.read(1)
        native_masks = scl_masks(scl)
        pilot_report["raw"]["SCL_native_profile"] = profile(scl_path)
        pilot_report["raw"]["SCL_native_class_counts"] = stats_int(scl)["class_counts"]
        pilot_report["raw"]["SCL_native_fractions"] = fractions(native_masks)
        for band in ("B02", "B03", "B04", "B08"):
            with rasterio.open(raw_dir / f"{band}.tif") as ds:
                dn = ds.read(1)
            pilot_report["raw"][band] = {"profile": profile(raw_dir / f"{band}.tif"), "stats": stats_int(dn)}
        pilot_report["rgb_cog"] = validate_cog(cog_path)
        report["pilot_prepared_scenes"].append(pilot_report)

    gpkg_paths = [
        ROOT / "data/processed/hydrography/osm/geourban-pilot-waterways.gpkg",
        ROOT / "data/processed/hydrography/osm/luanda-waterways.gpkg",
        ROOT / "data/pilot/prepared/geourban-pilot-waterways.gpkg",
        ROOT / "data/pilot/prepared/luanda-waterways.gpkg",
        ROOT / "data/pilot/prepared/2015/geourban-pilot-waterways.gpkg",
        ROOT / "data/pilot/prepared/2026/geourban-pilot-waterways.gpkg",
    ]
    for gpkg in gpkg_paths:
        if gpkg.exists():
            report["hydrography"].append(validate_gpkg(gpkg))

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(REPORT),
        "phase3_scene_count": len(report["phase3_scenes"]),
        "pilot_scene_count": len(report["pilot_prepared_scenes"]),
        "hydrography_count": len(report["hydrography"]),
        "defect_count": len(report["defects"]),
    }, indent=2))


if __name__ == "__main__":
    main()
