from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from pyproj import Geod
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
PC_CATALOG = "https://planetarycomputer.microsoft.com/api/stac/v1"
ASSET_ALIASES = {
    "B02": ("blue", "B02"),
    "B03": ("green", "B03"),
    "B04": ("red", "B04"),
    "B08": ("nir", "B08"),
    "SCL": ("scl", "SCL"),
}
WINDOWS = (
    ("2020", "2020-05-01", "2020-09-30"),
    ("2025", "2025-05-01", "2025-09-30"),
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Phase2/1.0"})


def intersection_fraction(feature_geometry: dict | None) -> float:
    if not feature_geometry:
        return 0.0
    aoi = shape(load_aoi()["geometry"])
    footprint = shape(feature_geometry)
    if footprint.is_empty:
        return 0.0
    return float(aoi.intersection(footprint).area / aoi.area)


def load_aoi() -> dict:
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    feature = document["features"][0]
    geometry = shape(feature["geometry"])
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("Consolidated AOI geometry is invalid")
    geod = Geod(ellps="WGS84")
    area_m2 = abs(geod.geometry_area_perimeter(geometry)[0])
    feature["properties"]["area_calculated_km2"] = round(area_m2 / 1_000_000, 3)
    AOI_PATH.write_text(
        json.dumps(document, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return feature


def normalize_assets(feature: dict, provider: str) -> dict[str, str]:
    assets = feature.get("assets") or {}
    normalized: dict[str, str] = {}
    for canonical, aliases in ASSET_ALIASES.items():
        for alias in aliases:
            asset = assets.get(alias)
            if isinstance(asset, dict) and asset.get("href"):
                normalized[canonical] = asset["href"]
                break
    return normalized


def normalize(feature: dict, provider: str) -> dict[str, Any]:
    properties = feature.get("properties") or {}
    cloud = properties.get("eo:cloud_cover")
    try:
        cloud_value = float(cloud) if cloud is not None else None
    except (TypeError, ValueError):
        cloud_value = None
    assets = normalize_assets(feature, provider)
    return {
        "id": str(feature["id"]),
        "provider": provider,
        "collection": feature.get("collection"),
        "datetime": properties.get("datetime")
        or properties.get("start_datetime"),
        "cloud_cover": cloud_value,
        "geometry_coverage_fraction": intersection_fraction(feature.get("geometry")),
        "bbox": feature.get("bbox"),
        "available_assets": sorted(assets),
        "required_assets_available": all(
            asset in assets for asset in ("B02", "B03", "B04", "B08", "SCL")
        ),
        "resolution_m": 10,
        "crs": properties.get("proj:code") or properties.get("proj:epsg"),
    }


def search(provider: str, start: str, end: str) -> list[dict[str, Any]]:
    polygon = shape(load_aoi()["geometry"])
    if provider == "earth-search":
        url = f"{EARTH_SEARCH}/search"
        payload = {
            "collections": ["sentinel-2-c1-l2a"],
            "bbox": list(polygon.bounds),
            "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
            "limit": 200,
            "query": {"eo:cloud_cover": {"lt": 40.001}},
        }
        collection = "sentinel-2-c1-l2a"
    else:
        url = f"{PC_CATALOG}/search"
        payload = {
            "collections": ["sentinel-2-l2a"],
            "bbox": list(polygon.bounds),
            "datetime": f"{start}/{end}",
            "limit": 200,
            "query": {"eo:cloud_cover": {"lt": 40.001}},
        }
        collection = "sentinel-2-l2a"
    response = SESSION.post(url, json=payload, timeout=(10, 90))
    response.raise_for_status()
    features = response.json().get("features", [])
    scenes = [normalize(feature, provider) for feature in features]
    return sorted(
        scenes,
        key=lambda scene: (
            scene["geometry_coverage_fraction"] < 0.999,
            scene["cloud_cover"] if scene["cloud_cover"] is not None else 100,
            scene["datetime"] or "",
        ),
    )


def main() -> None:
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "aoi_path": str(AOI_PATH.relative_to(ROOT)).replace("\\", "/"),
        "windows": [],
    }
    for year, start, end in WINDOWS:
        providers = {}
        for provider in ("earth-search", "planetary-computer"):
            try:
                scenes = search(provider, start, end)
            except Exception as exc:
                providers[provider] = {
                    "status": "catalog-error",
                    "error": str(exc),
                    "candidates": [],
                }
                continue
            eligible = [
                scene
                for scene in scenes
                if scene["geometry_coverage_fraction"] >= 0.999
                and scene["required_assets_available"]
            ]
            providers[provider] = {
                "status": "searched",
                "candidate_count": len(scenes),
                "eligible_count": len(eligible),
                "candidates": scenes,
            }
        report["windows"].append(
            {
                "year": year,
                "start": start,
                "end": end,
                "providers": providers,
            }
        )

    output = ROOT / "data" / "phase2" / "candidate_scenes_2020_2025.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "report": str(output.relative_to(ROOT)).replace("\\", "/"),
                "years": [
                    {
                        "year": window["year"],
                        "providers": {
                            provider: {
                                "status": data["status"],
                                "candidate_count": data.get("candidate_count", 0),
                                "eligible_count": data.get("eligible_count", 0),
                            }
                            for provider, data in window["providers"].items()
                        },
                    }
                    for window in report["windows"]
                ],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
