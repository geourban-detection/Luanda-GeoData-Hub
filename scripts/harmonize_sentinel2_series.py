from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings
from app.processing.harmonization import ANALYSIS_BANDS, harmonize_scene

ROOT = Path(__file__).resolve().parents[1]
PROCESSING_REPORT = ROOT / "metadata/acquisition_plans/FASE3_CORE_PROCESSING.json"
OUTPUT_REPORT = ROOT / "metadata/acquisition_plans/FASE3_HARMONIZATION.json"


def local_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def portable_path(record: dict[str, Any]) -> dict[str, Any]:
    result = dict(record)
    path = Path(result["path"])
    if path.is_absolute():
        result["path"] = path.relative_to(ROOT).as_posix()
    return result


def main() -> None:
    processing = json.loads(PROCESSING_REPORT.read_text(encoding="utf-8"))
    scenes = processing.get("scenes") or []
    if len(scenes) < 2:
        raise RuntimeError("Harmonization requires multiple processed scenes")
    reference_id = "earth-search:S2A_T33LUL_20200719T092922_L2A"
    reference_scene = next(
        (scene for scene in scenes if scene["scene_id"] == reference_id), None
    )
    if reference_scene is None:
        raise RuntimeError(f"Common grid reference is missing: {reference_id}")
    reference_path = local_path(reference_scene["cogs"]["B02"]["path"])
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )
    harmonized_scenes = []
    pending_scenes = list(processing.get("pending_scenes") or [])
    for scene in scenes:
        if not {"B04", "B08", "B11"}.issubset(scene["available_bands"]):
            pending_scenes.append(
                {
                    "scene_id": scene["scene_id"],
                    "reason": "B04, B08, B11 and SCL quality inputs are required",
                }
            )
            continue
        band_paths = {
            band: local_path(scene["cogs"][band]["path"])
            for band in ANALYSIS_BANDS
            if band in scene["cogs"]
        }
        quality_path = local_path(scene["quality_masks"]["quality_mask"]["path"])
        item_id = scene["scene_id"].split(":", 1)[-1]
        destination = ROOT / "data/processed/sentinel2/harmonized" / item_id
        result = harmonize_scene(
            scene_id=scene["scene_id"],
            reference_scene_id=reference_id,
            band_paths=band_paths,
            quality_path=quality_path,
            reference_path=reference_path,
            destination_dir=destination,
        )
        result["bands"] = {
            band: portable_path(record) for band, record in result["bands"].items()
        }
        result["quality_mask"] = portable_path(result["quality_mask"])
        scene_record = repository.get_scene(scene["scene_id"])
        if scene_record is None:
            raise ValueError(f"Scene is not registered in the catalog: {scene['scene_id']}")
        scene_record["harmonization"] = {
            "status": result["status"],
            "grid": result["grid"],
            "resampling": result["resampling"],
            "bands": result["bands"],
            "quality_mask": result["quality_mask"],
            "method": "bilinear reflectance; nearest-neighbour SCL quality classes",
            "processing_version": "common-grid-v1",
        }
        repository.upsert_scenes([scene_record])
        products = {
            f"harmonized_{band}_10m": record["path"]
            for band, record in result["bands"].items()
        }
        products["harmonized_quality_10m"] = result["quality_mask"]["path"]
        repository.register_scene_products(scene["scene_id"], "cogs", products)
        harmonized_scenes.append(result)

    cog_count = sum(
        len(scene["bands"]) + 1 for scene in harmonized_scenes
    )
    report = {
        "status": "completed" if not pending_scenes else "partial",
        "generated_at": datetime.now(UTC).isoformat(),
        "processing_version": "common-grid-v1",
        "reference_scene_id": reference_id,
        "scene_count": len(harmonized_scenes),
        "harmonized_cog_count": cog_count,
        "scenes": harmonized_scenes,
        "pending_scenes": pending_scenes,
    }
    OUTPUT_REPORT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "scenes": len(harmonized_scenes),
                "pending_scenes": len(pending_scenes),
                "cogs": cog_count,
            }
        )
    )


if __name__ == "__main__":
    main()
