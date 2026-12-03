from __future__ import annotations

from datetime import date
from typing import Any

import requests
from urllib3.util.retry import Retry

from app.acquisition.network import PinnedHTTPSAdapter, raise_for_no_redirect
from app.core.config import get_settings

EARTH_SEARCH_URL = get_settings().earth_search_url.rstrip("/")
COLLECTION = "sentinel-2-c1-l2a"
SESSION = requests.Session()
SESSION.trust_env = False
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/1.0"})
SESSION.mount(
    "https://",
    PinnedHTTPSAdapter(
        max_retries=Retry(
            total=3,
            connect=3,
            read=3,
            status=3,
            backoff_factor=0.5,
            status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET", "POST"),
        )
    ),
)
ASSET_ALIASES = {
    "B02": ("blue", "B02"),
    "B03": ("green", "B03"),
    "B04": ("red", "B04"),
    "B08": ("nir", "B08"),
    "B11": ("swir16", "B11"),
    "SCL": ("scl", "SCL"),
}


def get_feature(scene_id: str) -> dict[str, Any] | None:
    response = SESSION.get(
        f"{EARTH_SEARCH_URL}/collections/{COLLECTION}/items/{scene_id}",
        timeout=(10, 45),
        allow_redirects=False,
    )
    if response.status_code == 404:
        return None
    raise_for_no_redirect(response)
    return response.json()


def resolve_asset(
    feature: dict[str, Any],
    asset_name: str,
) -> dict[str, Any] | None:
    assets = feature.get("assets") or {}
    for alias in ASSET_ALIASES[asset_name]:
        asset = assets.get(alias)
        if isinstance(asset, dict) and asset.get("href"):
            return {
                "href": asset["href"],
                "type": asset.get("type"),
                "file_size": asset.get("file:size"),
                "roles": asset.get("roles") or [],
                "raster_bands": asset.get("raster:bands"),
                "asset_name": alias,
            }
    return None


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
    response = SESSION.post(
        f"{EARTH_SEARCH_URL}/search",
        json=payload,
        timeout=(10, 60),
        allow_redirects=False,
    )
    raise_for_no_redirect(response)
    return [normalize_feature(feature) for feature in response.json().get("features", [])]


def normalize_feature(
    feature: dict[str, Any], source: str = "earth-search"
) -> dict[str, Any]:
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
        "B11": usable_assets.get("swir16") or usable_assets.get("B11"),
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
    collection = feature.get("collection") or (
        COLLECTION if source == "earth-search" else "sentinel-2-l2a"
    )
    return {
        "id": f"{source}:{item_id}",
        "source": source,
        "source_name": (
            "Element84 Earth Search"
            if source == "earth-search"
            else "Microsoft Planetary Computer"
        ),
        "collection": collection,
        "provider_item_id": item_id,
        "acquired_at": acquired_at,
        "acquired_date": acquired_at[:10],
        "cloud_cover": cloud_value,
        "resolution_m": 10,
        "crs": properties.get("proj:code") or properties.get("proj:epsg"),
        "bbox": feature.get("bbox"),
        "geometry": feature.get("geometry"),
        "satellite_metadata": {
            key: properties[key]
            for key in (
                "platform",
                "instruments",
                "view:sun_elevation",
                "sat:relative_orbit",
                "sat:orbit_state",
                "s2:processing_baseline",
                "mgrs:utm_zone",
                "mgrs:latitude_band",
                "mgrs:grid_square",
                "s2:mgrs_tile",
            )
            if properties.get(key) is not None
        },
        "asset_sizes": {
            name: asset["file:size"]
            for name, asset in assets.items()
            if isinstance(asset, dict) and isinstance(asset.get("file:size"), (int, float))
        },
        "assets": usable_assets,
        "license": "Sentinel data is subject to Copernicus licensing",
        "renderable": bool(
            usable_assets.get("visual")
            or usable_assets.get("preview")
            or usable_assets.get("B04")
        ),
    }
