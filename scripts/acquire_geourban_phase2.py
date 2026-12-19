from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import planetary_computer
import requests

ROOT = Path(__file__).resolve().parents[1]
PC_SEARCH = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
EARTH_SEARCH = "https://earth-search.aws.element84.com/v1/search"
SELECTED_IDS = {
    "2020": (
        "S2A_MSIL2A_20200719T090601_R050_T33LUL_20200816T170838",
        "S2B_MSIL2A_20200704T090559_R050_T33LUL_20200919T020121",
        "S2A_MSIL2A_20200619T090601_R050_T33LUL_20200823T070215",
    ),
    "2025": (
        "S2B_MSIL2A_20250529T090559_R050_T33LUL_20250529T114058",
        "S2C_MSIL2A_20250613T090611_R050_T33LUL_20250613T130016",
        "S2C_MSIL2A_20250514T090611_R050_T33LUL_20250514T145716",
    ),
}
ASSETS = ("B02", "B03", "B04", "B08", "SCL")
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Phase2/1.0"})


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def search_selected() -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = {"2020": [], "2025": []}
    for year, ids in SELECTED_IDS.items():
        response = SESSION.post(
            PC_SEARCH,
            json={
                "ids": list(ids),
                "collections": ["sentinel-2-l2a"],
                "datetime": f"{year}-05-01/{year}-09-30",
                "limit": 100,
            },
            timeout=(10, 90),
        )
        response.raise_for_status()
        features = {
            feature["id"]: feature
            for feature in response.json().get("features", [])
        }
        for scene_id in ids:
            feature = features.get(scene_id)
            if feature:
                found[year].append(feature)
    return found


def search_earth_search_fallback(year: str) -> dict[str, dict[str, Any]]:
    if year != "2025":
        return {}
    response = SESSION.post(
        EARTH_SEARCH,
        json={
            "collections": ["sentinel-2-c1-l2a"],
            "bbox": [11.66847324400004, -18.039104, 24.087885635000077, -4.388063364999937],
            "datetime": "2025-05-10T00:00:00Z/2025-06-20T23:59:59Z",
            "limit": 200,
        },
        timeout=(10, 90),
    )
    response.raise_for_status()
    return {
        feature["id"]: feature
        for feature in response.json().get("features", [])
    }


def existing_asset_paths(year: str, scene_id: str) -> dict[str, Path] | None:
    timeseries = json.loads(
        (ROOT / "metadata" / "sentinel2_timeseries.json").read_text(
            encoding="utf-8"
        )
    )
    for result in timeseries["results"]:
        if str(result["year"]) != year:
            continue
        if result["item_id"] != scene_id:
            continue
        base = ROOT / result["spectral"]["path"]
        scl = ROOT / result["scene_classification"]["path"]
        if base.is_file() and scl.is_file():
            return {
                "B02": base,
                "B03": base,
                "B04": base,
                "B08": base,
                "SCL": scl,
            }
    return None


def download_asset(feature: dict[str, Any], asset_name: str, destination: Path) -> dict:
    asset = (feature.get("assets") or {}).get(asset_name)
    if not isinstance(asset, dict) or not asset.get("href"):
        raise ValueError(f"{feature['id']} does not provide {asset_name}")
    if destination.is_file() and destination.stat().st_size > 0:
        return {
            "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
            "bytes": destination.stat().st_size,
            "sha256": sha256(destination),
            "method": "resumed",
        }
    signed_url = planetary_computer.sign_url(asset["href"])
    response = SESSION.get(signed_url, timeout=(10, 300), stream=True)
    response.raise_for_status()
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    with destination.open("wb") as stream:
        for block in response.iter_content(chunk_size=1024 * 1024):
            if block:
                digest.update(block)
                stream.write(block)
    return {
        "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
        "bytes": destination.stat().st_size,
        "sha256": sha256(destination),
        "method": "downloaded",
    }


def download_earth_asset(feature: dict[str, Any], asset_name: str, destination: Path) -> dict:
    aliases = {
        "B02": ("blue", "B02"),
        "B03": ("green", "B03"),
        "B04": ("red", "B04"),
        "B08": ("nir", "B08"),
        "SCL": ("scl", "SCL"),
    }[asset_name]
    href = None
    assets = feature.get("assets") or {}
    for alias in aliases:
        asset = assets.get(alias)
        if isinstance(asset, dict) and asset.get("href"):
            href = asset["href"]
            break
    if not href:
        raise ValueError(f"{feature['id']} does not provide {asset_name}")
    if destination.is_file() and destination.stat().st_size > 0:
        return {
            "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
            "bytes": destination.stat().st_size,
            "sha256": sha256(destination),
            "method": "resumed",
        }
    last_error = None
    for attempt in range(3):
        try:
            response = SESSION.get(href, timeout=(10, 300), stream=True)
            response.raise_for_status()
            destination.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with destination.open("wb") as stream:
                for block in response.iter_content(chunk_size=1024 * 1024):
                    if block:
                        digest.update(block)
                        stream.write(block)
            return {
                "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
                "bytes": destination.stat().st_size,
                "sha256": sha256(destination),
                "method": "downloaded-earth-search",
            }
        except Exception as exc:
            last_error = exc
    raise RuntimeError(str(last_error))


def main() -> None:
    features = search_selected()
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "provider": "Microsoft Planetary Computer",
        "years": {},
    }
    for year, scenes in features.items():
        earth_fallback = (
            search_earth_search_fallback(year)
            if year == "2025"
            else {}
        )
        year_report = {
            "requested_ids": list(SELECTED_IDS[year]),
            "found_ids": [scene["id"] for scene in scenes],
            "missing_ids": [
                scene_id
                for scene_id in SELECTED_IDS[year]
                if not any(scene["id"] == scene_id for scene in scenes)
            ],
            "scenes": [],
        }
        for feature in scenes:
            scene_id = feature["id"]
            existing = existing_asset_paths(year, scene_id)
            raw_directory = (
                ROOT
                / "data"
                / "phase2"
                / "raw"
                / year
                / scene_id
            )
            raw_directory.mkdir(parents=True, exist_ok=True)
            assets_record: dict[str, dict] = {}
            if existing:
                for asset_name, source in existing.items():
                    assets_record[asset_name] = {
                        "path": str(source.relative_to(ROOT)).replace("\\", "/"),
                        "bytes": source.stat().st_size,
                        "sha256": sha256(source),
                        "method": "reused-existing-fase1",
                    }
            else:
                for asset_name in ASSETS:
                    try:
                        fallback_feature = None
                        if year == "2025":
                            acquisition_date = (feature.get("properties") or {}).get(
                                "datetime",
                                "",
                            )[:10]
                            fallback_feature = next(
                                (
                                    candidate
                                    for candidate in earth_fallback.values()
                                    if (
                                        (candidate.get("properties") or {}).get(
                                            "datetime",
                                            "",
                                        )[:10]
                                        == acquisition_date
                                    )
                                ),
                                None,
                            )
                        if fallback_feature:
                            assets_record[asset_name] = download_earth_asset(
                                fallback_feature,
                                asset_name,
                                raw_directory / f"{asset_name}.tif",
                            )
                        else:
                            assets_record[asset_name] = download_asset(
                                feature,
                                asset_name,
                                raw_directory / f"{asset_name}.tif",
                            )
                    except Exception as exc:
                        assets_record[asset_name] = {
                            "status": "failed",
                            "error": str(exc),
                        }

            properties = feature.get("properties") or {}
            year_report["scenes"].append(
                {
                    "id": scene_id,
                    "datetime": properties.get("datetime"),
                    "cloud_cover": properties.get("eo:cloud_cover"),
                    "bbox": feature.get("bbox"),
                    "geometry": feature.get("geometry"),
                    "crs": properties.get("proj:code")
                    or properties.get("proj:epsg"),
                    "resolution_m": 10,
                    "assets": assets_record,
                }
            )
        report["years"][year] = year_report

    output = ROOT / "data" / "phase2" / "acquisition_2020_2025.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "report": str(output.relative_to(ROOT)).replace("\\", "/"),
                "counts": {
                    year: len(data["scenes"])
                    for year, data in report["years"].items()
                },
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
