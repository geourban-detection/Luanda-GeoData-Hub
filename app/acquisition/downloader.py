from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests

SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/1.0"})


def download_scene_assets(
    scene: dict[str, Any],
    raw_directory: Path,
    asset_names: tuple[str, ...] = ("B02", "B03", "B04", "B08", "SCL"),
) -> tuple[dict[str, str], dict[str, str]]:
    raw_directory.mkdir(parents=True, exist_ok=True)
    downloads: dict[str, str] = {}
    checksums: dict[str, str] = {}
    for asset_name in asset_names:
        href = scene.get("assets", {}).get(asset_name)
        if not href:
            continue
        response = SESSION.get(href, timeout=(10, 300), stream=True)
        response.raise_for_status()
        destination = raw_directory / f"{scene['provider_item_id']}-{asset_name}.tif"
        digest = hashlib.sha256()
        with destination.open("wb") as stream:
            for block in response.iter_content(chunk_size=1024 * 1024):
                if block:
                    digest.update(block)
                    stream.write(block)
        downloads[asset_name] = str(destination)
        checksums[asset_name] = digest.hexdigest()
    if not downloads:
        raise ValueError("The selected scene does not expose supported raster assets")
    manifest = {
        "scene_id": scene["id"],
        "provider_item_id": scene["provider_item_id"],
        "acquired_at": scene["acquired_at"],
        "downloaded_at": datetime.now(UTC).isoformat(),
        "assets": downloads,
        "sha256": checksums,
    }
    manifest_path = raw_directory / "manifest.json"
    import json

    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return downloads, checksums
