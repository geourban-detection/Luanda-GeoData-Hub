from __future__ import annotations

import csv
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
AOI = {
    "type": "Polygon",
    "coordinates": [
        [[11.66847324400004, -18.039104], [24.087885635000077, -18.039104],
         [24.087885635000077, -4.388063364999937], [11.66847324400004, -4.388063364999937],
         [11.66847324400004, -18.039104]]
    ],
}
CATALOG_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"

COLLECTIONS = (
    ("sentinel-2-l2a", "2015-01-01/2026-12-31", "Sentinel-2 L2A"),
    ("sentinel-1-rtc", "2014-01-01/2026-12-31", "Sentinel-1 RTC"),
    ("cop-dem-glo-30", "2000-01-01/2026-12-31", "Copernicus DEM GLO-30"),
    ("esa-worldcover", "2020-01-01/2022-12-31", "ESA WorldCover"),
    ("jrc-gsw", "1984-01-01/2021-12-31", "JRC Global Surface Water"),
)


def main() -> None:
    rows = []
    for collection, date_range, title in COLLECTIONS:
        try:
            response = requests.post(
                f"{CATALOG_URL}/search",
                json={
                    "collections": [collection],
                    "intersects": AOI,
                    "datetime": date_range,
                    "limit": 3,
                    "sortby": [{"field": "datetime", "direction": "desc"}],
                },
                timeout=30,
            )
            response.raise_for_status()
            items = response.json().get("features", [])
        except Exception as exc:
            rows.append({
                "collection": collection,
                "title": title,
                "status": "catalog-error",
                "error": str(exc),
            })
            continue

        for item in items:
            assets = {
                name: asset.get("href", "")
                for name, asset in item.get("assets", {}).items()
                if name in {
                    "visual", "B02", "B03", "B04", "B08",
                    "VV", "VH", "data", "map", "tiles",
                }
            }
            rows.append({
                "collection": collection,
                "title": title,
                "status": "identified",
            "item_id": item["id"],
            "datetime": item["properties"].get("datetime", ""),
            "bbox": json.dumps(item.get("bbox", [])),
            "cloud_cover": item["properties"].get("eo:cloud_cover", ""),
                "assets": json.dumps(assets, ensure_ascii=False),
                "error": "",
            })

    output = ROOT / "metadata" / "stac_discovery.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "collection", "title", "status", "item_id", "datetime",
        "bbox", "cloud_cover", "assets", "error",
    ]
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Discovered {sum(row['status'] == 'identified' for row in rows)} STAC items")
    print(output)


if __name__ == "__main__":
    main()
