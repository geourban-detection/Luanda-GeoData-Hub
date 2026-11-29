from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import planetary_computer
import pystac_client
import requests

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
BANDS = ("B05", "B06", "B07", "B8A", "B11", "B12")
ESTIMATED_LOCAL_SIZE = 1382 * 1390 * 2


def probe_asset(href: str) -> dict:
    result = {"supports_range": False, "file_size_bytes": None, "range_status": None}
    try:
        head = requests.head(href, timeout=60, allow_redirects=True)
        size = head.headers.get("Content-Length")
        if size and size.isdigit():
            result["file_size_bytes"] = int(size)
    except requests.RequestException:
        pass
    try:
        response = requests.get(
            href,
            headers={"Range": "bytes=0-16383"},
            timeout=60,
            stream=True,
        )
        result["range_status"] = response.status_code
        result["supports_range"] = (
            response.status_code == 206
            and "Content-Range" in response.headers
        )
        response.close()
    except requests.RequestException:
        pass
    return result


def earth_assets() -> dict[str, dict]:
    client = pystac_client.Client.open("https://earth-search.aws.element84.com/v1")
    item = next(
        client.search(
            collections=["sentinel-2-c1-l2a"],
            ids=["S2A_T33LUL_20200719T092922_L2A"],
        ).items()
    )
    mapping = {
        "B05": "rededge1",
        "B06": "rededge2",
        "B07": "rededge3",
        "B8A": "nir08",
        "B11": "swir16",
        "B12": "swir22",
    }
    return {
        band: {
            "asset_id": asset_id,
            "asset": item.assets[asset_id],
        }
        for band, asset_id in mapping.items()
    }


def planetary_assets() -> dict[str, dict]:
    client = pystac_client.Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1"
    )
    item = next(
        client.search(
            collections=["sentinel-2-l2a"],
            ids=["S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636"],
        ).items()
    )
    item = planetary_computer.sign(item)
    return {
        band: {
            "asset_id": band,
            "asset": item.assets[band],
        }
        for band in BANDS
    }


def build_record(
    scene_id: str,
    product_id: str,
    baseline: str,
    collection: str,
    provider: str,
    band: str,
    asset_data: dict,
    aoi: dict,
) -> dict:
    asset = asset_data["asset"]
    probe = probe_asset(asset.href)
    return {
        "scene_id": scene_id,
        "product_id": product_id,
        "processing_baseline": baseline,
        "collection": collection,
        "band": band,
        "native_resolution": 20,
        "provider": provider,
        "asset_id": asset_data["asset_id"],
        "asset_href": asset.href,
        "media_type": asset.media_type,
        "file_size_bytes": probe["file_size_bytes"],
        "supports_range": probe["supports_range"],
        "range_status": probe["range_status"],
        "aoi": aoi,
        "estimated_local_size_bytes": ESTIMATED_LOCAL_SIZE,
        "authorization_status": "pending_approval",
        "download_status": "proposed",
    }


def main() -> None:
    aoi_path = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
    aoi_document = json.loads(aoi_path.read_text(encoding="utf-8"))
    aoi = aoi_document["features"][0]

    earth = earth_assets()
    planetary = planetary_assets()
    assets = []
    for band in BANDS:
        assets.append(
            build_record(
                "S2A_T33LUL_20200719T092922_L2A",
                "S2A_T33LUL_20200719T092922_L2A",
                "05.00",
                "sentinel-2-c1-l2a",
                "earth-search/aws",
                band,
                earth[band],
                aoi,
            )
        )
    for band in BANDS:
        assets.append(
            build_record(
                "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
                "S2A_MSIL2A_20220609T090601_N0510_R050_T33LUL_20240619T205636",
                "05.10",
                "sentinel-2-l2a",
                "planetary-computer/azure",
                band,
                planetary[band],
                aoi,
            )
        )

    manifest = {
        "generated_at": datetime.now(UTC).isoformat(),
        "manifest_status": "pending_approval",
        "download_authorized": False,
        "safe_download_allowed": False,
        "asset_count": len(assets),
        "assets": assets,
        "restrictions": [
            "Do not acquire these assets until each authorization_status is changed explicitly.",
            "Do not download SAFE packages.",
            "Do not reacquire B02, B03, B04 or SCL.",
            "Do not mix Processing Baselines.",
        ],
    }
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "manifest": str(DESTINATION),
        "asset_count": len(assets),
        "download_authorized": False,
    }, indent=2))


if __name__ == "__main__":
    main()
