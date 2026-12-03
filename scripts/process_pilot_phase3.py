from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rio_cogeo.cogeo import cog_translate, cog_validate

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings
from app.processing.radiometry import (
    RadiometricCalibration,
    calibration_from_metadata,
    convert_dn_to_reflectance,
)
from app.processing.scl_quality import SCLQualityPolicy, read_scl_aligned, scl_masks, write_mask

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "metadata" / "acquisition_plans" / "FASE3_CORE_EXECUTION.json"
SERIES_REPORT = ROOT / "metadata" / "acquisition_plans" / "FASE3_2_SERIES_EXECUTION.json"
PROCESSING_REPORT = ROOT / "metadata" / "acquisition_plans" / "FASE3_CORE_PROCESSING.json"
BANDS = ("B02", "B03", "B04", "B08", "B05", "B06", "B07", "B8A", "B11", "B12")
CORE_BANDS = ("B02", "B03", "B04", "B08")
MISSING_BANDS: tuple[str, ...] = ()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def portable_record(record: dict) -> dict:
    result = dict(record)
    path_value = result.get("path")
    if path_value:
        path = Path(path_value)
        if path.is_absolute():
            try:
                result["path"] = path.relative_to(ROOT).as_posix()
            except ValueError:
                pass
    return result


def make_cog(source: Path, destination: Path) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    cog_translate(
        str(source),
        str(destination),
        {
            "driver": "GTiff",
            "compress": "DEFLATE",
            "blockxsize": 512,
            "blockysize": 512,
        },
        indexes=[1],
        nodata=None,
        use_cog_driver=True,
        quiet=True,
    )
    valid, errors, warnings = cog_validate(str(destination), quiet=True)
    return {
        "path": destination.relative_to(ROOT).as_posix(),
        "sha256": sha256(destination),
        "valid": valid,
        "errors": errors,
        "warnings": warnings,
    }


def stretch_preview(
    reflectance_paths: dict[str, Path],
    destination: Path,
) -> dict:
    channels = []
    for band in ("B04", "B03", "B02"):
        with rasterio.open(reflectance_paths[band]) as source:
            values = source.read(1, masked=True)
        finite = values.compressed()
        finite = finite[np.isfinite(finite)]
        if finite.size:
            low, high = np.percentile(finite, (2, 98))
            if high <= low:
                high = low + 1
            stretched = np.ma.clip(
                (values.astype(np.float32) - low) * 255 / (high - low),
                0,
                255,
            )
            channels.append(stretched.filled(0).astype(np.uint8))
        else:
            channels.append(np.zeros(values.shape, dtype=np.uint8))
    Image.fromarray(np.dstack(channels), "RGB").save(destination)
    return {
        "path": destination.relative_to(ROOT).as_posix(),
        "sha256": sha256(destination),
        "bands": ["B04", "B03", "B02"],
        "percentiles": [2, 98],
    }


def stretch_false_color_preview(
    reflectance_paths: dict[str, Path],
    mask_path: Path,
    destination: Path,
) -> dict:
    channels = []
    with rasterio.open(mask_path) as mask_source:
        valid_mask = mask_source.read(1) != 0
    for band in ("B08", "B04", "B03"):
        with rasterio.open(reflectance_paths[band]) as source:
            values = source.read(1, masked=True)
        sampled = np.asarray(values)[valid_mask]
        sampled = sampled[np.isfinite(sampled)]
        if sampled.size:
            low, high = np.percentile(sampled, (2, 98))
            if high <= low:
                high = low + 1
            stretched = np.ma.clip(
                (values.astype(np.float32) - low) * 255 / (high - low),
                0,
                255,
            )
            channels.append(stretched.filled(0).astype(np.uint8))
        else:
            channels.append(np.zeros(values.shape, dtype=np.uint8))
    Image.fromarray(np.dstack(channels), "RGB").save(destination)
    return {
        "path": destination.relative_to(ROOT).as_posix(),
        "sha256": sha256(destination),
        "bands": ["B08", "B04", "B03"],
        "percentiles": [2, 98],
        "valid_mask": str(mask_path),
    }


def process_scene(scene: dict) -> dict:
    directory = ROOT / scene["directory"]
    raw = directory / "raw"
    metadata = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
    prepared = directory / "phase3"
    reflectance_dir = prepared / "reflectance"
    quality_dir = prepared / "quality"
    cog_dir = prepared / "cogs"
    prepared.mkdir(parents=True, exist_ok=True)

    product = {
        "scene_id": scene["scene_id"],
        "processing_date": datetime.now(UTC).isoformat(),
        "processing_version": "phase3-v1",
        "readiness_status": "ready_partial",
        "available_bands": [],
        "missing_bands": list(MISSING_BANDS),
        "reflectance": {},
        "quality": {},
        "previews": {},
        "cogs": {},
        "statistics": {},
    }

    reflectance_paths: dict[str, Path] = {}
    for band in BANDS:
        source = raw / f"{band}.tif"
        if not source.is_file() and band not in CORE_BANDS:
            item_id = scene["scene_id"].split(":", 1)[-1]
            source = ROOT / "data/raw/phase3_1_authorized" / item_id / f"{band}.tif"
        if not source.is_file():
            continue
        calibration = calibration_from_metadata(metadata, band)
        if calibration is None:
            calibration = RadiometricCalibration(
                quantification_value=10000,
                boa_add_offset=-1000,
                source="verified-phase3-fallback-pb05",
            )
        destination = reflectance_dir / f"{band}_reflectance.tif"
        record = convert_dn_to_reflectance(source, destination, calibration)
        cog_record = make_cog(destination, cog_dir / f"{band}_reflectance.tif")
        product["available_bands"].append(band)
        product["reflectance"][band] = record
        product["cogs"][band] = cog_record
        reflectance_paths[band] = destination

    product["missing_bands"] = [
        band for band in BANDS if band not in product["available_bands"]
    ]

    scl_source = raw / "SCL.tif"
    if scl_source.is_file() and reflectance_paths:
        aligned_scl, scl_profile = read_scl_aligned(
            scl_source,
            next(iter(reflectance_paths.values())),
        )
        aligned_path = quality_dir / "SCL_aligned.tif"
        aligned_profile = scl_profile.copy()
        aligned_profile.update(dtype="uint8", nodata=0, compress="DEFLATE")
        quality_dir.mkdir(parents=True, exist_ok=True)
        with rasterio.open(aligned_path, "w", **aligned_profile) as target:
            target.write(aligned_scl, 1)
            target.update_tags(SOURCE="SCL", RESAMPLING="nearest")
        product["cogs"]["SCL"] = make_cog(aligned_path, cog_dir / "SCL.tif")

        policy = SCLQualityPolicy(
            dilate_cloud_pixels=0,
            dilate_shadow_pixels=0,
            reject_unclassified=True,
            reject_defective=True,
            accept_water=True,
            accept_dark_areas=True,
        )
        masks = scl_masks(aligned_scl, policy)
        for name, mask in masks.items():
            mask_path = quality_dir / f"{name}.tif"
            record = write_mask(mask_path, mask, scl_profile, policy, name)
            record["cog"] = make_cog(mask_path, cog_dir / f"{name}.tif")
            product["quality"][name] = record

        pixels = aligned_scl.size
        product["statistics"] = {
            "total_pixels": int(pixels),
            "valid_data_fraction": float(masks["valid_data_mask"].mean()),
            "cloud_fraction": float(masks["cloud_mask"].mean()),
            "cloud_shadow_fraction": float(masks["cloud_shadow_mask"].mean()),
            "water_fraction": float(masks["water_mask"].mean()),
            "uncertain_fraction": float(masks["uncertain_pixel_mask"].mean()),
            "invalid_fraction": float(masks["invalid_pixel_mask"].mean()),
        }

    if all(band in reflectance_paths for band in ("B04", "B03", "B02")):
        preview_dir = prepared / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        product["previews"]["rgb"] = stretch_preview(
            reflectance_paths,
            preview_dir / "rgb.png",
        )
        valid_mask_path = quality_dir / "valid_data_mask.tif"
        if valid_mask_path.is_file():
            product["previews"]["false_color"] = stretch_false_color_preview(
                reflectance_paths,
                valid_mask_path,
                preview_dir / "false_color.png",
            )

    report_path = prepared / "phase3_report.json"
    report_path.write_text(
        json.dumps(product, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    product["report"] = str(report_path)
    return product


def main() -> None:
    core_report = json.loads(REPORT.read_text(encoding="utf-8"))
    series_report = json.loads(SERIES_REPORT.read_text(encoding="utf-8"))
    candidates = core_report["scenes"] + series_report["scenes"]
    report_scenes = []
    pending_scenes = []
    for scene in candidates:
        directory = ROOT / scene["directory"]
        raw_files = list((directory / "raw").glob("*.tif"))
        item_id = scene["scene_id"].split(":", 1)[-1]
        if not raw_files and not list(
            (ROOT / "data/raw/phase3_1_authorized" / item_id).glob("*.tif")
        ):
            pending_scenes.append(
                {"scene_id": scene["scene_id"], "reason": "analysis assets pending acquisition"}
            )
            continue
        report_scenes.append(scene)

    report = {"scenes": report_scenes}
    results = [process_scene(scene) for scene in report["scenes"]]
    settings = get_settings()
    repository = CatalogRepository(settings.catalog_data_dir / "hub_catalog.sqlite3")

    for scene, product in zip(report["scenes"], results):
        scene_record = repository.get_scene(scene.get("catalog_scene_id", scene["scene_id"]))
        if scene_record is None:
            continue
        prepared = ROOT / scene["directory"] / "phase3"
        cogs = {
            band: record["path"]
            for band, record in product["cogs"].items()
            if isinstance(record, dict)
        }
        for mask_name, mask_record in product["quality"].items():
            cog_record = mask_record.get("cog")
            if isinstance(cog_record, dict):
                cogs[mask_name] = cog_record["path"]
        previews = {
            name: record["path"]
            for name, record in product["previews"].items()
            if isinstance(record, dict)
        }
        scene_record["readiness_status"] = "ready_partial"
        scene_record["available_bands"] = product["available_bands"]
        scene_record["missing_bands"] = product["missing_bands"]
        scene_record["quality_metadata"] = {
            **product["statistics"],
            "validation_status": "validated",
            "processing_stage": "phase3-v1",
        }
        scene_record["phase3_report"] = (
            prepared / "phase3_report.json"
        ).relative_to(ROOT).as_posix()
        scene_record["processing_version"] = "phase3-v1"
        repository.upsert_scenes([scene_record])
        repository.register_scene_products(
            scene["scene_id"],
            "cogs",
            cogs,
        )
        if previews:
            repository.register_scene_products(
                scene["scene_id"],
                "previews",
                previews,
            )

    output = ROOT / "data" / "geourban" / "pilot_phase3_processing.json"
    output.write_text(
        json.dumps({"scenes": results}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    processing_records = []
    for product in results:
        quality = {}
        for name, record in product["quality"].items():
            portable = portable_record(record)
            if isinstance(record.get("cog"), dict):
                portable["cog"] = portable_record(record["cog"])
            quality[name] = portable
        processing_records.append(
            {
                "scene_id": product["scene_id"],
                "processing_version": product["processing_version"],
                "readiness_status": product["readiness_status"],
                "available_bands": product["available_bands"],
                "missing_bands": product["missing_bands"],
                "statistics": product["statistics"],
                "cogs": {
                    name: portable_record(record)
                    for name, record in product["cogs"].items()
                    if isinstance(record, dict)
                },
                "quality_masks": quality,
                "previews": {
                    name: portable_record(record)
                    for name, record in product["previews"].items()
                },
                "report": Path(product["report"]).relative_to(ROOT).as_posix(),
            }
        )
    PROCESSING_REPORT.write_text(
        json.dumps(
            {
                "status": "completed" if not pending_scenes else "partial",
                "generated_at": datetime.now(UTC).isoformat(),
                "source_execution": REPORT.relative_to(ROOT).as_posix(),
                "scene_count": len(processing_records),
                "pending_scene_count": len(pending_scenes),
                "pending_scenes": pending_scenes,
                "cog_count": sum(len(scene["cogs"]) + sum(
                    bool(mask.get("cog")) for mask in scene["quality_masks"].values()
                ) for scene in processing_records),
                "scenes": processing_records,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"scenes": len(results), "report": str(output)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
