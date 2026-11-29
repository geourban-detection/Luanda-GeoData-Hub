from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import planetary_computer
import pystac_client
import requests

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "metadata" / "acquisition_plans" / "GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json"
REPORT = ROOT / "docs" / "FASE3_1_HISTORICAL_SERIES_ACQUISITION_PLAN.md"
AOI = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
PRIMARY_BANDS = ("B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12")
EARTH_ASSET_KEYS = {
    "B02": "blue", "B03": "green", "B04": "red", "B05": "rededge1",
    "B06": "rededge2", "B07": "rededge3", "B08": "nir", "B8A": "nir08",
    "B11": "swir16", "B12": "swir22", "SCL": "scl",
}


def probe_asset(href: str) -> dict:
    result = {"size_bytes": None, "head_status": None, "range_status": None, "supports_range": False}
    try:
        head = requests.head(href, timeout=60, allow_redirects=True)
        result["head_status"] = head.status_code
        size = head.headers.get("Content-Length")
        if size and size.isdigit():
            result["size_bytes"] = int(size)
    except requests.RequestException:
        pass
    try:
        response = requests.get(href, headers={"Range": "bytes=0-16383"}, timeout=60, stream=True)
        result["range_status"] = response.status_code
        result["supports_range"] = response.status_code == 206 and "Content-Range" in response.headers
        response.close()
    except requests.RequestException:
        pass
    return result


def earth_item(item_id: str) -> dict:
    client = pystac_client.Client.open("https://earth-search.aws.element84.com/v1")
    items = list(client.search(collections=["sentinel-2-c1-l2a"], ids=[item_id]).items())
    if not items:
        raise KeyError(item_id)
    return {"item": items[0], "collection": "sentinel-2-c1-l2a", "provider": "earth-search/aws"}


def pc_item(item_id: str, collection: str = "sentinel-2-l2a") -> dict:
    client = pystac_client.Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    items = list(client.search(collections=[collection], ids=[item_id]).items())
    if not items:
        raise KeyError(item_id)
    item = planetary_computer.sign(items[0])
    return {"item": item, "collection": collection, "provider": "planetary-computer/azure"}


def resolve_asset(resolution: dict, band: str) -> dict | None:
    item = resolution["item"]
    if resolution["provider"].startswith("earth-search"):
        key = EARTH_ASSET_KEYS[band]
    else:
        key = band
    asset = item.assets.get(key)
    if asset is None:
        return None
    probe = probe_asset(asset.href)
    return {
        "band": band,
        "category": "auxiliary" if band in ("SCL", "AOT", "WVP") else "primary",
        "native_resolution": 20 if band in ("B05", "B06", "B07", "B8A", "B11", "B12", "SCL") else 10,
        "provider": resolution["provider"],
        "stac_collection": resolution["collection"],
        "stac_item": item.id,
        "stac_asset_key": key,
        "asset_id": key,
        "asset_href": asset.href,
        "media_type": asset.media_type,
        "file_size_bytes": probe["size_bytes"],
        "supports_range": probe["supports_range"],
        "head_status": probe["head_status"],
        "range_status": probe["range_status"],
        "range_bytes": "0-16383" if probe["supports_range"] else None,
    }


def local_asset_exists(year: str, band: str) -> tuple[bool, str | None, str | None]:
    candidates = []
    if band == "SCL":
        candidates = list((ROOT / "data" / "raw" / "satellite" / "sentinel-2" / year).rglob("*SCL*.tif"))
    else:
        candidates = list((ROOT / "data" / "raw" / "satellite" / "sentinel-2" / year).rglob(f"*{band}*.tif"))
    for path in candidates:
        if path.is_file():
            return True, str(path.relative_to(ROOT)).replace("\\", "/"), None
    return False, None, None


def make_observation(
    year: str,
    date: str,
    scene_id: str,
    product_id: str,
    baseline: str,
    collection: str,
    lot: str,
    resolution: dict,
    missing_bands: list[str],
    acquisition_status: str,
) -> dict:
    assets = []
    for band in missing_bands:
        remote = resolve_asset(resolution, band)
        local, local_path, sha256 = local_asset_exists(year, band)
        if remote is None:
            continue
        assets.append({
            **remote,
            "exists_locally": local,
            "is_canonical": False if local else True,
            "validated": local,
            "local_path": local_path,
            "sha256": sha256,
            "required_to_acquire": not local,
            "acquisition_status": "not_required" if local else acquisition_status,
            "download_status": "not_started" if not local else "not_required",
        })
    return {
        "year": int(year),
        "date": date,
        "scene_id": scene_id,
        "product_id": product_id,
        "platform": scene_id.split("_")[0],
        "tile": "33LUL",
        "processing_baseline": baseline,
        "collection_type": collection,
        "lot": lot,
        "assets": assets,
    }


def candidate_summary(items: list[dict]) -> list[dict]:
    result = []
    for scene in sorted(items, key=lambda value: (-value.get("local_quality", {}).get("valid_fraction", 0), value.get("cloud_cover", 100)))[:5]:
        result.append({
            "date": scene["datetime"][:10],
            "datetime": scene["datetime"],
            "id": scene["id"],
            "platform": scene["platform"],
            "processing_baseline": scene["processing_baseline"],
            "tile": "33LUL",
            "orbit": None,
            "catalog_cloud_cover_percent": scene["cloud_cover"],
            "aoi_valid_fraction": scene.get("local_quality", {}).get("valid_fraction"),
            "origin": scene["provider"],
            "ten_primary_assets_available": scene["required_assets_available"],
            "scl_available": "SCL" in scene["assets_available"],
            "aoi_coverage_fraction": scene["geometry_coverage_fraction"],
            "provider": scene["provider"],
        })
    return result


def main() -> None:
    aoi = json.loads(AOI.read_text(encoding="utf-8"))
    qualified = json.loads((ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json").read_text(encoding="utf-8"))
    candidates_2025 = [scene for scene in qualified["scenes"] if scene["datetime"].startswith("2025")]

    observations = []
    # Existing pilot/lotes 1: represented as already-authorized gaps, not downloaded here.
    observations.append({
        "year": 2020,
        "date": "2020-07-19",
        "scene_id": "S2A_T33LUL_20200719T092922_L2A",
        "product_id": "S2A_T33LUL_20200719T092922_L2A",
        "platform": "Sentinel-2A",
        "tile": "33LUL",
        "processing_baseline": "05.00",
        "collection_type": "Collection-1",
        "lot": "lot-1-pilots",
        "assets": [],
    })
    observations.append({
        "year": 2022,
        "date": "2022-06-09",
        "scene_id": "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
        "product_id": "S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636",
        "platform": "Sentinel-2A",
        "tile": "33LUL",
        "processing_baseline": "05.10",
        "collection_type": "Collection-1",
        "lot": "lot-1-pilots",
        "assets": [],
    })

    pilot_manifest_path = ROOT / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
    pilot_manifest = json.loads(pilot_manifest_path.read_text(encoding="utf-8"))
    for pilot_asset in pilot_manifest["assets"]:
        year = 2020 if pilot_asset["scene_id"].startswith("S2A_T33LUL_20200719") else 2022
        observation = next(item for item in observations if item["year"] == year and item["lot"] == "lot-1-pilots")
        observation["assets"].append({
            "band": pilot_asset["band"],
            "category": "primary",
            "native_resolution": 20,
            "provider": pilot_asset["provider"],
            "stac_collection": "sentinel-2-c1-l2a" if year == 2020 else "sentinel-2-l2a",
            "stac_item": pilot_asset["product_id"],
            "stac_asset_key": pilot_asset["asset_id"],
            "asset_id": pilot_asset["asset_id"],
            "asset_href": pilot_asset["asset_href"],
            "media_type": pilot_asset["media_type"],
            "file_size_bytes": pilot_asset["file_size_bytes"],
            "supports_range": pilot_asset["supports_range"],
            "head_status": 200,
            "range_status": pilot_asset["range_status"],
            "range_bytes": "0-16383",
            "exists_locally": False,
            "is_canonical": True,
            "validated": False,
            "local_path": None,
            "sha256": None,
            "required_to_acquire": True,
            "acquisition_status": "approved",
            "download_status": "pending",
        })

    # Resolve only the canonical observation asset sets needed for the plan.
    observations.append(make_observation("2021", "2021-05-25", "S2A_T33LUL_20210525T092806_L2A", "S2A_MSIL2A_20210525T090601_N0500_R050_T33LUL_20230208T152723.SAFE", "05.00", "Collection-1", "lot-2", earth_item("S2A_T33LUL_20210525T092806_L2A"), [*PRIMARY_BANDS, "SCL"], "pending_approval"))
    observations.append(make_observation("2022", "2022-06-04", "S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858", "S2B_MSIL2A_20220604T090559_N0510_R050_T33LUL_20240630T011858.SAFE", "05.10", "Collection-1", "lot-2", pc_item("S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858"), [*PRIMARY_BANDS, "SCL"], "pending_approval"))
    observations.append(make_observation("2023", "2023-09-07", "S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818", "S2B_MSIL2A_20230907T090559_N0510_R050_T33LUL_20240916T152818.SAFE", "05.10", "Collection-1", "lot-3", pc_item("S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818"), [*("B05", "B06", "B07", "B8A", "B11", "B12")], "pending_approval"))
    observations.append(make_observation("2024", "2024-08-02", "S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248", "S2B_MSIL2A_20240802T090559_N0511_R050_T33LUL_20240802T121248.SAFE", "05.11", "operational", "lot-3", pc_item("S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248"), [*("B05", "B06", "B07", "B8A", "B11", "B12")], "pending_approval"))
    observations.append(make_observation("2025", "2025-05-29", "S2B_MSIL2A_20250529T090559_R050_T33LUL_20250529T114058", "S2B_MSIL2A_20250529T090559_N0511_R050_T33LUL_20250529T114058.SAFE", "05.11", "operational", "lot-4", earth_item("S2B_T33LUL_20250529T092331_L2A"), [*("B05", "B06", "B07", "B8A", "B11", "B12"), "SCL"], "pending_approval"))

    top2025 = candidate_summary(candidates_2025)
    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "download_authorized": False,
        "safe_download_allowed": False,
        "aoi": aoi,
        "observations": observations,
        "candidates_2025": top2025,
        "recommended_2025": top2025[2] if len(top2025) > 2 else (top2025[0] if top2025 else None),
        "lot_summary": {},
        "restrictions": [
            "Do not initiate Sentinel-2 raster downloads.",
            "Do not acquire SAFE packages.",
            "Do not modify existing rasters.",
            "Do not change Lot 1 approval.",
            "Do not mark discovered items analysis_ready.",
        ],
    }
    for lot in ("lot-1-pilots", "lot-2", "lot-3", "lot-4"):
        count = sum(len(item["assets"]) for item in observations if item["lot"] == lot)
        manifest["lot_summary"][lot] = {"asset_count": count}

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "manifest": str(DESTINATION),
        "observations": len(observations),
        "recommended_2025": manifest["recommended_2025"],
        "lot_summary": manifest["lot_summary"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
