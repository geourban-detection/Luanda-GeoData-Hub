from __future__ import annotations

import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
SEARCH = "https://earth-search.aws.element84.com/v1/search"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Phase2/1.0"})

REPAIRS = (
    ("2020", "2020-06-19", "S2A_MSIL2A_20200619T090601_R050_T33LUL_20200823T070215", "B08", "nir"),
    (
        "2025",
        "2025-06-13",
        "S2C_MSIL2A_20250613T090611_R050_T33LUL_20250613T130016",
        "B03",
        "green",
    ),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    report_path = ROOT / "data" / "phase2" / "acquisition_2020_2025.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    repairs = []
    for year, date, scene_id, asset_name, alias in REPAIRS:
        start = f"{date}T00:00:00Z"
        end = f"{date}T23:59:59Z"
        response = SESSION.post(
            SEARCH,
            json={
                "collections": ["sentinel-2-c1-l2a"],
                "bbox": [13.20, -8.95, 13.45, -8.70],
                "datetime": f"{start}/{end}",
                "limit": 100,
            },
            timeout=(10, 90),
        )
        response.raise_for_status()
        candidate = next(
            (
                feature
                for feature in response.json().get("features", [])
                if (feature.get("properties") or {}).get("datetime", "")[:10] == date
                and str(feature.get("id", "")).startswith(
                    "S2A" if year == "2020" else "S2C"
                )
                and "T33LUL" in str(feature.get("id", ""))
            ),
            None,
        )
        if candidate is None:
            repairs.append({"year": year, "scene_id": scene_id, "status": "no-alternative"})
            continue
        href = ((candidate.get("assets") or {}).get(alias) or {}).get("href")
        if not href:
            repairs.append({"year": year, "scene_id": scene_id, "status": "asset-missing"})
            continue
        scene = next(
            scene
            for scene in report["years"][year]["scenes"]
            if scene["id"] == scene_id
        )
        destination = ROOT / scene["assets"][asset_name]["path"]
        destination.unlink(missing_ok=True)
        response = SESSION.get(href, timeout=(10, 300), stream=True)
        response.raise_for_status()
        digest = hashlib.sha256()
        destination.parent.mkdir(parents=True, exist_ok=True)
        with destination.open("wb") as stream:
            for block in response.iter_content(chunk_size=1024 * 1024):
                if block:
                    digest.update(block)
                    stream.write(block)
        scene["assets"][asset_name].update(
            {
                "bytes": destination.stat().st_size,
                "sha256": sha256(destination),
                "method": "replaced-earth-search",
                "alternative_scene_id": candidate["id"],
            }
        )
        repairs.append(
            {
                "year": year,
                "scene_id": scene_id,
                "asset": asset_name,
                "alternative_scene_id": candidate["id"],
                "status": "replaced",
                "bytes": destination.stat().st_size,
            }
        )
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(repairs, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
