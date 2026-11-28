from __future__ import annotations

import json
from pathlib import Path

from app.acquisition.pilot import AUTHORIZED_SCENES, pilot_directory, provider_for

ROOT = Path(__file__).resolve().parents[1]
BANDS = ("B02", "B03", "B04", "B08", "SCL")


def main() -> None:
    preview = {
        "acquisition_allowed": True,
        "scene_count": len(AUTHORIZED_SCENES),
        "scenes": [],
    }
    for provider_name, scene_id, year in AUTHORIZED_SCENES:
        provider = provider_for(provider_name)
        feature = provider.get_feature(scene_id)
        if feature is None:
            preview["scenes"].append(
                {
                    "scene_id": scene_id,
                    "provider": provider_name,
                    "status": "not-found",
                }
            )
            continue
        assets = {}
        existing = {}
        directory = pilot_directory(provider_name, year, scene_id)
        for band in BANDS:
            resolved = provider.resolve_asset(feature, band)
            assets[band] = resolved is not None
            local_path = directory / "raw" / f"{band}.tif"
            existing[band] = local_path.is_file() and local_path.stat().st_size > 0
        properties = feature.get("properties") or {}
        preview["scenes"].append(
            {
                "scene_id": scene_id,
                "provider": provider_name,
                "status": "verified",
                "datetime": properties.get("datetime"),
                "collection": feature.get("collection"),
                "processing_baseline": properties.get("s2:processing_baseline")
                or properties.get("processing_baseline"),
                "assets": assets,
                "existing_local_assets": existing,
                "pilot_directory": str(directory.relative_to(ROOT)).replace(
                    "\\",
                    "/",
                ),
            }
        )

    output = ROOT / "data" / "geourban" / "pilot_acquisition_preview.json"
    output.write_text(
        json.dumps(preview, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(preview, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
