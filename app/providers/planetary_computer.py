from __future__ import annotations

from typing import Any

import planetary_computer
import requests

from app.core.config import get_settings

PC_ROOT = get_settings().planetary_computer_stac_url.rstrip("/")
COLLECTION = "sentinel-2-l2a"
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/1.0"})
ASSET_ALIASES = {
    "B02": ("B02", "blue"),
    "B03": ("B03", "green"),
    "B04": ("B04", "red"),
    "B08": ("B08", "nir"),
    "SCL": ("SCL", "scl"),
}


def get_feature(scene_id: str) -> dict[str, Any] | None:
    response = SESSION.get(
        f"{PC_ROOT}/collections/{COLLECTION}/items/{scene_id}",
        timeout=(10, 45),
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


def resolve_asset(
    feature: dict[str, Any],
    asset_name: str,
) -> dict[str, Any] | None:
    assets = feature.get("assets") or {}
    for alias in ASSET_ALIASES[asset_name]:
        asset = assets.get(alias)
        if isinstance(asset, dict) and asset.get("href"):
            href = asset["href"]
            try:
                href = planetary_computer.sign_url(href)
            except Exception:
                return None
            return {
                "href": href,
                "type": asset.get("type"),
                "file_size": asset.get("file:size"),
                "roles": asset.get("roles") or [],
                "raster_bands": asset.get("raster:bands"),
                "asset_name": alias,
            }
    return None
