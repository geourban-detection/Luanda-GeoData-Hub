from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import planetary_computer
import rasterio
import requests
from rasterio.mask import mask
from rasterio.warp import transform_geom
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "geourban" / "sentinel2_inventory_2020_2025.json"
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
PC_ROOT = "https://planetarycomputer.microsoft.com/api/stac/v1"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Qualification/1.0"})


def load_aoi():
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    feature = document["features"][0]
    geometry = shape(feature["geometry"])
    if geometry.is_empty or not geometry.is_valid:
        raise ValueError("AOI geometry is invalid")
    return geometry


def get_feature(provider: str, scene_id: str) -> dict | None:
    if provider == "earth-search":
        collection = "sentinel-2-c1-l2a"
        url = f"{EARTH_SEARCH}/collections/{collection}/items/{scene_id}"
    else:
        collection = "sentinel-2-l2a"
        url = f"{PC_ROOT}/collections/{collection}/items/{scene_id}"
    try:
        response = SESSION.get(url, timeout=(10, 45))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()
    except Exception:
        return None


def measure_scl(feature: dict, provider: str, aoi) -> dict[str, Any]:
    assets = feature.get("assets") or {}
    scl_asset = assets.get("scl") or assets.get("SCL")
    if not isinstance(scl_asset, dict) or not scl_asset.get("href"):
        return {
            "status": "asset-unavailable",
            "method": "remote-http-range-not-tested",
            "valid_fraction": None,
        }
    href = scl_asset["href"]
    if provider == "planetary-computer":
        try:
            href = planetary_computer.sign_url(href)
        except Exception as exc:
            return {
                "status": "asset-signing-error",
                "error": str(exc),
                "valid_fraction": None,
            }
    try:
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            GDAL_HTTP_MAX_RETRY="2",
            GDAL_HTTP_RETRY_DELAY="1",
        ):
            with rasterio.open(href) as source:
                projected = transform_geom(
                    "EPSG:4326",
                    source.crs,
                    aoi.__geo_interface__,
                )
                data, _ = mask(source, [projected], crop=True)
        classes = data[0]
        valid_values = classes[np.asarray(classes) != 0]
        if valid_values.size == 0:
            return {
                "status": "measured",
                "method": "remote-scl-20m-cog-range-read",
                "valid_fraction": 0.0,
                "invalid_fraction": 1.0,
                "pixel_count": 0,
            }
        valid_count = int(np.isin(valid_values, (4, 5, 6)).sum())
        class_counts = {
            str(int(value)): int((valid_values == value).sum())
            for value in np.unique(valid_values)
        }
        return {
            "status": "measured",
            "method": "remote-scl-20m-cog-range-read",
            "valid_fraction": float(valid_count / valid_values.size),
            "invalid_fraction": float(1 - valid_count / valid_values.size),
            "pixel_count": int(valid_values.size),
            "valid_pixel_count": valid_count,
            "class_counts": class_counts,
        }
    except Exception as exc:
        return {
            "status": "remote-read-error",
            "error": str(exc),
            "valid_fraction": None,
        }


def inspect_one(candidate: dict[str, Any], aoi) -> dict[str, Any]:
    result = dict(candidate)
    provider = candidate["provider"]
    scene_id = candidate["id"]
    feature = get_feature(provider, scene_id)
    if feature is None:
        earth_feature = (
            get_feature("earth-search", scene_id)
            if provider != "earth-search"
            else None
        )
        pc_feature = (
            get_feature("planetary-computer", scene_id)
            if provider != "planetary-computer"
            else None
        )
        feature = earth_feature or pc_feature
        if feature is not None:
            result["alternate_provider_match"] = True
    if feature is None:
        result["qualification_status"] = "not-verified"
        result["asset_validation"] = "catalog-and-direct-item-not-found"
        result["local_quality"] = {
            "status": "not-verified",
            "valid_fraction": None,
        }
        return result

    properties = feature.get("properties") or {}
    assets = feature.get("assets") or {}
    required_assets = {}
    for name in ("B02", "B03", "B04", "B08", "SCL"):
        aliases = (
            ("B02", "blue") if name == "B02"
            else ("B03", "green") if name == "B03"
            else ("B04", "red") if name == "B04"
            else ("B08", "nir") if name == "B08"
            else ("SCL", "scl")
        )
        href = None
        expected_size = None
        media_type = None
        asset_href = None
        raster_bands = None
        for alias in aliases:
            asset = assets.get(alias)
            if isinstance(asset, dict) and asset.get("href"):
                href = True
                expected_size = asset.get("file:size")
                media_type = asset.get("type")
                asset_href = str(asset["href"]).split("?", 1)[0]
                raster_bands = asset.get("raster:bands")
                break
        required_assets[name] = {
            "available": bool(href),
            "media_type": media_type,
            "expected_size": expected_size,
            "href": asset_href,
            "raster_bands": raster_bands,
        }

    complete = all(asset["available"] for asset in required_assets.values())
    local_quality = measure_scl(feature, provider, aoi)
    result["provider_item_feature"] = True
    result["platform"] = properties.get("platform") or properties.get("constellation")
    result["processing_baseline"] = (
        properties.get("s2:processing_baseline")
        or properties.get("processing_baseline")
        or result.get("processing_baseline")
    )
    result["quantification_value"] = (
        properties.get("sentinel2:quantification_value")
        or properties.get("raster:bands")
    )
    result["boa_add_offset"] = properties.get("s2:boa_add_offset")
    result["asset_validation"] = required_assets
    result["all_essential_assets_available"] = complete
    result["local_quality"] = local_quality

    fraction = local_quality.get("valid_fraction")
    if not complete:
        status = "rejected"
    elif fraction is not None and fraction >= 0.90:
        status = "selected-candidate"
    elif fraction is not None and fraction >= 0.80:
        status = "reserve"
    elif fraction is not None:
        status = "rejected"
    else:
        status = "not-verified"
    result["qualification_status"] = status
    return result


def deduplicate(candidates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    duplicate_count = 0
    for candidate in candidates:
        date = (candidate.get("datetime") or "")[:10]
        platform = str(candidate.get("platform") or "sentinel-2").lower()
        key = f"{date}:{platform}"
        if key in unique:
            duplicate_count += 1
            providers = unique[key].setdefault("duplicate_providers", [])
            if candidate["provider"] not in providers:
                providers.append(candidate["provider"])
            continue
        candidate["duplicate_providers"] = [candidate["provider"]]
        unique[key] = candidate
    return list(unique.values()), duplicate_count


def select_by_year(
    qualified: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    selections: dict[str, list[dict[str, Any]]] = {}
    for year in range(2020, 2026):
        year_scenes = [
            scene
            for scene in qualified
            if (scene.get("datetime") or "").startswith(str(year))
        ]
        measured = [
            scene
            for scene in year_scenes
            if scene["qualification_status"] in ("selected-candidate", "reserve")
        ]
        measured.sort(
            key=lambda scene: (
                scene["local_quality"].get("valid_fraction")
                if scene["local_quality"].get("valid_fraction") is not None
                else -1,
                scene["geometry_coverage_fraction"],
            ),
            reverse=True,
        )

        selected = []
        used_months: set[str] = set()
        for scene in measured:
            if len(selected) >= 4:
                break
            month = (scene["datetime"] or "")[:7]
            if month in used_months:
                continue
            selected.append(scene)
            used_months.add(month)
        if len(selected) < 4:
            for scene in measured:
                if len(selected) >= 4:
                    break
                if scene not in selected:
                    selected.append(scene)

        for scene in selected:
            scene["final_state"] = "selected"
        selections[str(year)] = selected
    return selections


def main() -> None:
    aoi = load_aoi()
    inventory = json.loads(MANIFEST.read_text(encoding="utf-8"))
    candidates = []
    for year_data in inventory["years"].values():
        candidates.extend(year_data["candidates"])

    unique, duplicate_count = deduplicate(candidates)
    print(
        json.dumps(
            {
                "catalog_entries": len(candidates),
                "unique_entries": len(unique),
                "duplicates": duplicate_count,
            },
            indent=2,
        )
    )

    qualified = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(inspect_one, candidate, aoi): candidate
            for candidate in unique
        }
        for future in as_completed(futures):
            qualified.append(future.result())
    qualified.sort(
        key=lambda scene: (
            scene.get("datetime") or "",
            scene["id"],
        )
    )

    selections = select_by_year(qualified)
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "aoi": {
            "path": str(AOI_PATH.relative_to(ROOT)).replace("\\", "/"),
            "epsg": 4326,
        },
        "audit": {
            "catalog_entries": len(candidates),
            "unique_entries": len(unique),
            "duplicates_removed": duplicate_count,
            "acquisitions_started": False,
            "method": "Remote SCL range reads; no spectral bands downloaded",
        },
        "scenes": qualified,
        "selections": selections,
    }

    output_dir = ROOT / "data" / "geourban"
    output_dir.mkdir(parents=True, exist_ok=True)
    qualified_json = output_dir / "qualified_sentinel2_2020_2025.json"
    qualified_json.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    csv_path = output_dir / "qualified_sentinel2_2020_2025.csv"
    import csv

    fieldnames = [
        "year",
        "id",
        "provider",
        "datetime",
        "cloud_cover",
        "geometry_coverage_fraction",
        "processing_baseline",
        "local_valid_fraction",
        "local_quality_status",
        "all_essential_assets_available",
        "qualification_status",
        "final_state",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for scene in qualified:
            local_quality = scene.get("local_quality") or {}
            writer.writerow(
                {
                    "year": (scene.get("datetime") or "")[:4],
                    "id": scene["id"],
                    "provider": scene["provider"],
                    "datetime": scene["datetime"],
                    "cloud_cover": scene["cloud_cover"],
                    "geometry_coverage_fraction": scene[
                        "geometry_coverage_fraction"
                    ],
                    "processing_baseline": scene.get("processing_baseline"),
                    "local_valid_fraction": local_quality.get("valid_fraction"),
                    "local_quality_status": local_quality.get("status"),
                    "all_essential_assets_available": scene.get(
                        "all_essential_assets_available"
                    ),
                    "qualification_status": scene["qualification_status"],
                    "final_state": scene.get("final_state", ""),
                }
            )

    print(
        json.dumps(
            {
                "qualified_json": str(qualified_json.relative_to(ROOT)).replace(
                    "\\",
                    "/",
                ),
                "csv": str(csv_path.relative_to(ROOT)).replace("\\", "/"),
                "qualified": len(qualified),
                "selected": sum(len(value) for value in selections.values()),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
