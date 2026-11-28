from __future__ import annotations

import json
from pathlib import Path

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
PILOT_REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"


def main() -> None:
    report = json.loads(PILOT_REPORT.read_text(encoding="utf-8"))
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )
    scenes = []
    acquisitions = []
    for scene in report["scenes"]:
        if scene["status"] not in ("completed", "partial"):
            continue
        metadata_path = ROOT / scene["directory"] / "metadata.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        normalized = {
            "id": scene["scene_id"],
            "source": scene["provider"],
            "source_name": (
                "Element84 Earth Search"
                if scene["provider"] == "earth-search"
                else "Microsoft Planetary Computer"
            ),
            "provider_item_id": scene["scene_id"],
            "acquired_at": metadata.get("datetime"),
            "acquired_date": (
                metadata.get("datetime") or ""
            )[:10],
            "resolution_m": 10,
            "crs": "EPSG:32733",
            "assets": {
                band: str(record["path"])
                for band, record in scene["band_records"].items()
            },
            "license": "Copernicus Sentinel Data Legal Notice",
            "renderable": True,
            "processing_baseline": metadata.get("processing_baseline"),
            "quantification_value": metadata.get(
                "quantification_value"
            ),
            "boa_add_offset": metadata.get("boa_add_offset"),
            "local_directory": str(
                ROOT / scene["directory"]
            ),
            "cogs": {
                band: str(
                    ROOT
                    / scene["directory"]
                    / "cog"
                    / f"{band}.tif"
                )
                for band in ("B02", "B03", "B04", "B08", "SCL")
                if (
                    ROOT
                    / scene["directory"]
                    / "cog"
                    / f"{band}.tif"
                ).is_file()
            },
        }
        scenes.append(normalized)
        acquisition = repository.create_acquisition(
            scene["scene_id"],
            scene["provider"],
        )
        acquisition = repository.update_acquisition(
            acquisition["id"],
            status=(
                "completed"
                if scene["status"] == "completed"
                else "failed"
            ),
            raw_directory=str(ROOT / scene["directory"] / "raw"),
            prepared_path=str(
                ROOT / scene["directory"] / "raw"
            ),
            error="; ".join(scene["failures"])
            if scene["failures"]
            else None,
        )
        acquisitions.append(acquisition)
    repository.upsert_scenes(scenes)
    output = ROOT / "data" / "geourban" / "pilot_catalog_registration.json"
    output.write_text(
        json.dumps(
            {
                "scenes": len(scenes),
                "acquisitions": [
                    {
                        "id": item["id"],
                        "scene_id": item["scene_id"],
                        "status": item["status"],
                    }
                    for item in acquisitions
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {"scenes": len(scenes), "acquisitions": len(acquisitions)},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
