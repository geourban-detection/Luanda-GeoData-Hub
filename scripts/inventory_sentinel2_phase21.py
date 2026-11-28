from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import requests
from pyproj import Geod
from rasterio.mask import mask
from rasterio.warp import transform_geom
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1"
PLANETARY_COMPUTER_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
YEARS = range(2020, 2026)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Phase2.1/1.0"})
ASSET_ALIASES = {
    "B02": ("blue", "B02"),
    "B03": ("green", "B03"),
    "B04": ("red", "B04"),
    "B08": ("nir", "B08"),
    "SCL": ("scl", "SCL"),
}


def load_aoi() -> dict:
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    feature = document["features"][0]
    geometry = shape(feature["geometry"])
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("AOI is invalid")
    geod = Geod(ellps="WGS84")
    area_m2 = abs(geod.geometry_area_perimeter(geometry)[0])
    feature["properties"]["area_calculated_km2"] = round(area_m2 / 1_000_000, 3)
    return {
        "document": document,
        "feature": feature,
        "geometry": geometry,
        "area_km2": area_m2 / 1_000_000,
    }


def geometry_coverage(feature_geometry: dict | None, aoi) -> float:
    if not feature_geometry:
        return 0.0
    footprint = shape(feature_geometry)
    if footprint.is_empty:
        return 0.0
    return float(aoi.intersection(footprint).area / aoi.area)


def normalize_feature(feature: dict, provider: str, aoi) -> dict[str, Any]:
    properties = feature.get("properties") or {}
    assets = feature.get("assets") or {}
    available_assets: dict[str, str] = {}
    for canonical, aliases in ASSET_ALIASES.items():
        for alias in aliases:
            asset = assets.get(alias)
            if isinstance(asset, dict) and asset.get("href"):
                available_assets[canonical] = str(asset["href"])
                break
    cloud = properties.get("eo:cloud_cover")
    try:
        cloud_value = float(cloud) if cloud is not None else None
    except (TypeError, ValueError):
        cloud_value = None
    return {
        "id": str(feature["id"]),
        "dedupe_key": f"{provider}:{feature['id']}",
        "provider": provider,
        "collection": feature.get("collection"),
        "platform": properties.get("platform")
        or properties.get("constellation")
        or "Sentinel-2",
        "datetime": properties.get("datetime")
        or properties.get("start_datetime"),
        "cloud_cover": cloud_value,
        "geometry_coverage_fraction": geometry_coverage(
            feature.get("geometry"),
            aoi,
        ),
        "bbox": feature.get("bbox"),
        "assets_available": sorted(available_assets),
        "required_assets_available": all(
            asset in available_assets
            for asset in ("B02", "B03", "B04", "B08", "SCL")
        ),
        "resolution_m": 10,
        "crs": properties.get("proj:code") or properties.get("proj:epsg"),
        "processing_baseline": properties.get("s2:processing_baseline")
        or properties.get("processing_baseline"),
        "radiometric_saturation": properties.get("s2:datastrip")
        or properties.get("sentinel2:product_baseline"),
        "radiometric_tags": {
            key: value
            for key, value in properties.items()
            if key.startswith(("eo:", "s2:", "sentinel2:", "proj:", "raster:"))
        },
        "license": feature.get("license"),
        "asset_state": "catalogued",
        "local_quality": None,
    }


def search_provider(provider: str, year: int, aoi) -> list[dict[str, Any]]:
    polygon = aoi
    if provider == "earth-search":
        url = f"{EARTH_SEARCH_URL}/search"
        payload = {
            "collections": ["sentinel-2-c1-l2a"],
            "bbox": list(polygon.bounds),
            "datetime": f"{year}-05-01T00:00:00Z/{year}-09-30T23:59:59Z",
            "limit": 200,
            "query": {"eo:cloud_cover": {"lt": 100.001}},
        }
    else:
        url = f"{PLANETARY_COMPUTER_URL}/search"
        payload = {
            "collections": ["sentinel-2-l2a"],
            "bbox": list(polygon.bounds),
            "datetime": f"{year}-05-01/{year}-09-30",
            "limit": 200,
        }
    response = SESSION.post(url, json=payload, timeout=(10, 90))
    response.raise_for_status()
    features = response.json().get("features", [])
    return [normalize_feature(feature, provider, polygon) for feature in features]


def local_scl_quality(scl_path: Path, aoi) -> dict[str, Any] | None:
    if not scl_path.is_file():
        return None
    try:
        with rasterio.open(scl_path) as source:
            projected = transform_geom(
                "EPSG:4326",
                source.crs,
                aoi.__geo_interface__,
            )
            data, _ = mask(source, [projected], crop=True)
        classes = data[0]
        values = classes[np.asarray(classes) != 0]
        if values.size == 0:
            return {
                "scl_path": str(scl_path.relative_to(ROOT)).replace("\\", "/"),
                "status": "invalid",
                "valid_fraction": 0.0,
            }
        valid = np.isin(values, (4, 5, 6)).sum()
        class_counts = {
            str(int(value)): int((values == value).sum())
            for value in np.unique(values)
        }
        return {
            "scl_path": str(scl_path.relative_to(ROOT)).replace("\\", "/"),
            "status": "measured",
            "valid_fraction": float(valid / values.size),
            "invalid_fraction": float(1 - valid / values.size),
            "valid_pixel_count": int(valid),
            "pixel_count": int(values.size),
            "class_counts": class_counts,
        }
    except Exception as exc:
        return {
            "scl_path": str(scl_path.relative_to(ROOT)).replace("\\", "/"),
            "status": "read-error",
            "error": str(exc),
        }


def existing_scl_quality_map() -> dict[str, dict[str, Any]]:
    quality: dict[str, dict[str, Any]] = {}
    timeseries_path = ROOT / "metadata" / "sentinel2_timeseries.json"
    if timeseries_path.is_file():
        timeseries = json.loads(timeseries_path.read_text(encoding="utf-8"))
        aoi = load_aoi()["geometry"]
        for result in timeseries.get("results", []):
            scl_record = result.get("scene_classification") or {}
            relative = scl_record.get("path")
            if relative:
                quality[str(result["item_id"])] = local_scl_quality(
                    ROOT / relative,
                    aoi,
                )

    acquisition_path = ROOT / "data" / "phase2" / "acquisition_2020_2025.json"
    if acquisition_path.is_file():
        acquisition = json.loads(acquisition_path.read_text(encoding="utf-8"))
        aoi = load_aoi()["geometry"]
        for year_data in acquisition["years"].values():
            for scene in year_data["scenes"]:
                scl = scene["assets"].get("SCL") or {}
                relative = scl.get("path")
                if relative:
                    quality[str(scene["id"])] = local_scl_quality(
                        ROOT / relative,
                        aoi,
                    )
    return quality


def triage(scenes: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    candidates = [
        scene
        for scene in scenes
        if scene["geometry_coverage_fraction"] >= 0.999
        and scene["required_assets_available"]
    ]
    primary = []
    restricted = []
    unsuitable = []
    pending_quality = []
    for scene in candidates:
        quality = scene.get("local_quality") or {}
        fraction = quality.get("valid_fraction")
        if fraction is None:
            pending_quality.append(scene)
        elif fraction >= 0.90:
            primary.append(scene)
        elif fraction >= 0.80:
            restricted.append(scene)
        else:
            unsuitable.append(scene)
    return {
        "primary": primary,
        "restricted": restricted,
        "unsuitable": unsuitable,
        "pending_local_quality": pending_quality,
    }


def select_candidates(
    triage_groups: dict[str, list[dict[str, Any]]],
    limit: int = 6,
) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    selected_ids: set[str] = set()
    used_months: set[str] = set()

    measured = (
        triage_groups["primary"]
        + triage_groups["restricted"]
    )
    measured = sorted(
        measured,
        key=lambda scene: (
            scene["cloud_cover"]
            if scene["cloud_cover"] is not None
            else 100,
            scene["datetime"] or "",
        ),
    )
    for scene in measured:
        if len(selected) >= limit:
            break
        month = (scene["datetime"] or "")[:7]
        if month in used_months and len(selected) < 3:
            continue
        selected.append(scene)
        selected_ids.add(scene["id"])
        used_months.add(month)

    pending = triage_groups["pending_local_quality"]
    pending = sorted(
        pending,
        key=lambda scene: (
            scene["geometry_coverage_fraction"] < 0.999,
            scene["cloud_cover"]
            if scene["cloud_cover"] is not None
            else 100,
            scene["datetime"] or "",
        ),
    )
    for scene in pending:
        if len(selected) >= limit:
            break
        if scene["id"] in selected_ids:
            continue
        month = (scene["datetime"] or "")[:7]
        if month in used_months:
            continue
        selected.append(scene)
        selected_ids.add(scene["id"])
        used_months.add(month)

    if len(selected) < limit:
        for scene in pending:
            if len(selected) >= limit:
                break
            if scene["id"] in selected_ids:
                continue
            selected.append(scene)
            selected_ids.add(scene["id"])

    return [
        {
            "id": scene["id"],
            "provider": scene["provider"],
            "datetime": scene["datetime"],
            "cloud_cover": scene["cloud_cover"],
            "geometry_coverage_fraction": scene["geometry_coverage_fraction"],
            "required_assets_available": scene["required_assets_available"],
            "processing_baseline": scene["processing_baseline"],
            "local_quality_status": (
                scene["local_quality"]["status"]
                if scene["local_quality"]
                else "pending-scl-acquisition"
            ),
            "local_valid_fraction": (
                scene["local_quality"].get("valid_fraction")
                if scene["local_quality"]
                else None
            ),
            "selection_reason": (
                "measured local SCL quality"
                if scene["local_quality"]
                else "catalog candidate pending local SCL quality"
            ),
        }
        for scene in selected
    ]


def main() -> None:
    aoi = load_aoi()
    quality_map = existing_scl_quality_map()
    inventory: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "aoi": {
            "path": str(AOI_PATH.relative_to(ROOT)).replace("\\", "/"),
            "id": aoi["feature"]["properties"]["id"],
            "epsg": aoi["feature"]["properties"]["epsg"],
            "bounds": shape(aoi["feature"]["geometry"]).bounds,
            "area_calculated_km2": aoi["area_km2"],
        },
        "providers": {
            "earth-search": {"status": "independent-public-catalog"},
            "planetary-computer": {"status": "independent-public-catalog"},
            "copernicus-data-space": {"status": "not-configured-in-this-inventory-pass"},
        },
        "years": {},
    }
    for year in YEARS:
        provider_results = {}
        provider_scenes: list[dict[str, Any]] = []
        for provider in ("earth-search", "planetary-computer"):
            try:
                scenes = search_provider(
                    provider,
                    year,
                    aoi["geometry"],
                )
                provider_results[provider] = {
                    "status": "searched",
                    "candidate_count": len(scenes),
                }
                provider_scenes.extend(scenes)
            except Exception as exc:
                provider_results[provider] = {
                    "status": "catalog-error",
                    "error": str(exc),
                    "candidate_count": 0,
                }

        deduplicated: dict[str, dict[str, Any]] = {}
        for scene in provider_scenes:
            scene["local_quality"] = quality_map.get(scene["id"])
            if scene["local_quality"] is None:
                scene_date = (scene["datetime"] or "")[:10]
                same_date_pc_ids = [
                    candidate
                    for candidate in provider_scenes
                    if candidate["provider"] == "planetary-computer"
                    and (candidate["datetime"] or "")[:10] == scene_date
                ]
                for candidate in same_date_pc_ids:
                    candidate_quality = quality_map.get(candidate["id"])
                    if candidate_quality is not None:
                        scene["local_quality"] = candidate_quality
                        break
            platform = str(scene["platform"]).lower()
            key = f"{(scene['datetime'] or '')[:10]}:{platform}"
            existing = deduplicated.get(key)
            if existing is None:
                deduplicated[key] = scene
            elif (
                scene["geometry_coverage_fraction"]
                > existing["geometry_coverage_fraction"]
            ):
                deduplicated[key] = scene
        scenes = sorted(
            deduplicated.values(),
            key=lambda scene: (
                not scene["required_assets_available"],
                scene["geometry_coverage_fraction"] < 0.999,
                scene["cloud_cover"]
                if scene["cloud_cover"] is not None
                else 100,
                scene["datetime"] or "",
            ),
        )
        triage_groups = triage(scenes)
        primary = triage_groups["primary"]
        inventory["years"][str(year)] = {
            "window": {"start": f"{year}-05-01", "end": f"{year}-09-30"},
            "providers": provider_results,
            "candidate_count": len(scenes),
            "eligible_count": len(primary)
            + len(triage_groups["restricted"]),
            "primary_count": len(primary),
            "restricted_count": len(triage_groups["restricted"]),
            "unsuitable_count": len(triage_groups["unsuitable"]),
            "pending_local_quality_count": len(
                triage_groups["pending_local_quality"]
            ),
            "selected_for_validation": select_candidates(triage_groups),
            "candidates": scenes,
            "triage": triage_groups,
        }

    output = ROOT / "data" / "geourban" / "sentinel2_inventory_2020_2025.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(inventory, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    summary = {
        "manifest": str(output.relative_to(ROOT)).replace("\\", "/"),
        "years": {
            year: {
                "candidates": data["candidate_count"],
                "eligible": data["eligible_count"],
                "primary": data["primary_count"],
                "restricted": data["restricted_count"],
                "unsuitable": data["unsuitable_count"],
            }
            for year, data in inventory["years"].items()
        },
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
