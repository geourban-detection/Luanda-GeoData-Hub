from __future__ import annotations

import os
from datetime import date
from typing import Any

import requests

EARTH_SEARCH_URL = os.environ.get(
    "EARTH_SEARCH_URL",
    "https://earth-search.aws.element84.com/v1",
)
COLLECTION = "sentinel-2-c1-l2a"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/1.0"})


def search_sentinel2(
    start: date,
    end: date,
    bbox: list[float],
    cloud_max: float = 60,
    limit: int = 100,
) -> list[dict[str, Any]]:
    payload = {
        "collections": [COLLECTION],
        "bbox": bbox,
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "limit": min(limit, 200),
        "query": {"eo:cloud_cover": {"lt": float(cloud_max) + 0.001}},
        "sortby": [{"field": "properties.datetime", "direction": "desc"}],
    }
    response = SESSION.post(f"{EARTH_SEARCH_URL}/search", json=payload, timeout=(10, 60))
    response.raise_for_status()
    return [normalize_feature(feature) for feature in response.json().get("features", [])]


def normalize_feature(feature: dict[str, Any]) -> dict[str, Any]:
    properties = feature.get("properties") or {}
    assets = feature.get("assets") or {}
    acquired_at = properties.get("datetime") or properties.get("start_datetime") or ""
    usable_assets = {}
    for name, asset in assets.items():
        href = asset.get("href") if isinstance(asset, dict) else None
        if href:
            usable_assets[name] = href
    asset_aliases = {
        "B02": usable_assets.get("blue") or usable_assets.get("B02"),
        "B03": usable_assets.get("green") or usable_assets.get("B03"),
        "B04": usable_assets.get("red") or usable_assets.get("B04"),
        "B08": usable_assets.get("nir") or usable_assets.get("B08"),
        "SCL": usable_assets.get("scl") or usable_assets.get("SCL"),
    }
    usable_assets.update(
        {name: href for name, href in asset_aliases.items() if href}
    )
    cloud = properties.get("eo:cloud_cover")
    try:
        cloud_value = float(cloud) if cloud is not None else None
    except (TypeError, ValueError):
        cloud_value = None
    item_id = str(feature.get("id") or "")
    return {
        "id": f"earth-search:{item_id}",
        "source": "earth-search",
        "source_name": "Element84 Earth Search",
        "collection": feature.get("collection") or COLLECTION,
        "provider_item_id": item_id,
        "acquired_at": acquired_at,
        "acquired_date": acquired_at[:10],
        "cloud_cover": cloud_value,
        "resolution_m": 10,
        "crs": properties.get("proj:code") or properties.get("proj:epsg"),
        "bbox": feature.get("bbox"),
        "assets": usable_assets,
        "license": "Sentinel data is subject to Copernicus licensing",
        "renderable": bool(
            usable_assets.get("visual")
            or usable_assets.get("preview")
            or usable_assets.get("B04")
        ),
    }
