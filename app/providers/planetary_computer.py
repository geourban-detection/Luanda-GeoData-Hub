from __future__ import annotations

from typing import Any

import planetary_computer
import requests
from urllib3.util.retry import Retry

from app.acquisition.network import PinnedHTTPSAdapter, raise_for_no_redirect
from app.core.config import get_settings

PC_ROOT = get_settings().planetary_computer_stac_url.rstrip("/")
COLLECTION = "sentinel-2-l2a"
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
            allowed_methods=("GET",),
        )
    ),
)
ASSET_ALIASES = {
    "B02": ("B02", "blue"),
    "B03": ("B03", "green"),
    "B04": ("B04", "red"),
    "B08": ("B08", "nir"),
    "B11": ("B11", "swir16"),
    "SCL": ("SCL", "scl"),
}


def get_feature(scene_id: str) -> dict[str, Any] | None:
    response = SESSION.get(
        f"{PC_ROOT}/collections/{COLLECTION}/items/{scene_id}",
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
