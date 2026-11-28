from __future__ import annotations

import json
from pathlib import Path

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data" / "pilot" / "geourban_phase1_inventory.json"
VALIDATION = ROOT / "data" / "pilot" / "geourban_phase1_validation.json"


def main() -> None:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    settings = get_settings()
    repository = CatalogRepository(settings.catalog_data_dir / "hub_catalog.sqlite3")

    scenes = []
    acquisitions = []
    composites = []
    for product in inventory["products"]:
        scene = product["scene"]
        scene["source"] = scene["provider"]
        scene["dataset_stage"] = "pilot-original-and-prepared"
        scene["aoi_id"] = inventory["aoi"]["properties"]["id"]
        scene["pilot_quality"] = product["quality"]
        scene["prepared"] = product["prepared"]
        scenes.append(scene)

        acquisition = repository.create_acquisition(scene["id"], scene["provider"])
        acquisition = repository.update_acquisition(
            acquisition["id"],
            status="completed",
            raw_directory=str(
                ROOT
                / "data"
                / "pilot"
                / "raw"
                / product["period"]
                / scene["id"]
            ),
            prepared_path=product["prepared"]["rgb"],
            sha256=None,
        )
        acquisitions.append(acquisition)

        composite = repository.create_composite(
            [scene["id"]],
            scene["datetime"][:10],
            scene["datetime"][:10],
        )
        cog_record = next(
            (
                item
                for item in validation["cogs"]
                if f"/{product['period']}-RGB-cog.tif" in item["cog"].replace("\\", "/")
            ),
            None,
        )
        composite = repository.update_composite(
            composite["id"],
            status="completed",
            path=str(
                ROOT
                / (
                    cog_record["cog"]
                    if cog_record
                    else product["prepared"]["rgb"]
                )
            ),
            provenance={
                scene["id"]: scene["datetime"] or "",
            },
        )
        composites.append(composite)

    repository.upsert_scenes(scenes)
    report = {
        "scenes": len(scenes),
        "acquisitions": [
            {"id": item["id"], "status": item["status"], "scene_id": item["scene_id"]}
            for item in acquisitions
        ],
        "composites": [
            {"id": item["id"], "status": item["status"], "path": item["path"]}
            for item in composites
        ],
    }
    output = ROOT / "data" / "pilot" / "geourban_phase1_catalog_registration.json"
    output.write_text(
        __import__("json").dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
