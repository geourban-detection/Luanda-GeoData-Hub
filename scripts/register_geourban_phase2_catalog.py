from __future__ import annotations

import json
from pathlib import Path

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
ACQUISITION = ROOT / "data" / "phase2" / "acquisition_2020_2025.json"
COMPOSITES = ROOT / "data" / "phase2" / "composites_2020_2025.json"
VALIDATION = ROOT / "data" / "phase2" / "validation_2020_2025.json"


def main() -> None:
    acquisition = json.loads(ACQUISITION.read_text(encoding="utf-8"))
    composites = json.loads(COMPOSITES.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )

    registered_scenes = []
    for year in ("2020", "2025"):
        for scene in acquisition["years"][year]["scenes"]:
            normalized = {
                "id": scene["id"],
                "source": "planetary-computer",
                "source_name": "Microsoft Planetary Computer",
                "collection": "sentinel-2-l2a",
                "provider_item_id": scene["id"],
                "acquired_at": scene["datetime"],
                "acquired_date": scene["datetime"][:10],
                "cloud_cover": scene["cloud_cover"],
                "resolution_m": scene["resolution_m"],
                "crs": f"EPSG:{scene['crs']}" if isinstance(scene["crs"], int) else scene["crs"],
                "bbox": scene["bbox"],
                "assets": {
                    name: (
                        str(ROOT / record["path"])
                        if "path" in record
                        else ""
                    )
                    for name, record in scene["assets"].items()
                },
                "license": "Copernicus Sentinel Data Legal Notice",
                "renderable": True,
                "phase": "Fase 2",
                "aoi_id": "geourban-central-luanda-pilot",
            }
            registered_scenes.append(normalized)
    repository.upsert_scenes(registered_scenes)

    registered_composites = []
    cog_by_year = {
        item["year"]: item
        for item in validation["cogs"]
    }
    for year in ("2020", "2025"):
        scene_ids = [
            scene["id"]
            for scene in acquisition["years"][year]["scenes"]
        ]
        composite = repository.create_composite(
            scene_ids,
            f"{year}-05-01",
            f"{year}-09-30",
        )
        composite = repository.update_composite(
            composite["id"],
            status="completed",
            path=str(ROOT / cog_by_year[year]["cog"]),
            provenance=composites["products"][year]["provenance_table"],
        )
        registered_composites.append(composite)

    output = ROOT / "data" / "phase2" / "catalog_registration_2020_2025.json"
    output.write_text(
        json.dumps(
            {
                "scenes": len(registered_scenes),
                "composites": [
                    {
                        "id": item["id"],
                        "status": item["status"],
                        "path": item["path"],
                    }
                    for item in registered_composites
                ],
            },
            ensure_ascii=False,
            indent=2,
        ) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "scenes": len(registered_scenes),
                "composites": len(registered_composites),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
