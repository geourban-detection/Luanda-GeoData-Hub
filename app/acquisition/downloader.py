from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import rasterio
import requests
from rasterio.windows import Window
from urllib3.util.retry import Retry

from app.acquisition.network import PinnedHTTPSAdapter, get_remote_response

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
REQUIRED_ASSETS = ("B02", "B03", "B04", "B08", "SCL")
OPERATION_ASSETS = {
    "rgb": ("B02", "B03", "B04", "SCL"),
    "ndvi": ("B04", "B08", "SCL"),
    "ndbi": ("B08", "B11", "SCL"),
    "composite": ("B02", "B03", "B04", "SCL"),
    "standard": REQUIRED_ASSETS,
}
ASSET_RESOLUTIONS_M = {
    "B01": 60,
    "B02": 10,
    "B03": 10,
    "B04": 10,
    "B05": 20,
    "B06": 20,
    "B07": 20,
    "B08": 10,
    "B8A": 20,
    "B09": 60,
    "B10": 60,
    "B11": 20,
    "B12": 20,
    "SCL": 20,
}


def required_assets_for_operation(operation: str) -> tuple[str, ...]:
    try:
        return OPERATION_ASSETS[operation]
    except KeyError as exc:
        raise ValueError(f"Unsupported acquisition operation: {operation}") from exc


def validate_raster_asset(path: Path, asset_name: str) -> dict[str, Any]:
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f"{asset_name}: file is missing or empty")
    try:
        with rasterio.open(path) as dataset:
            if dataset.count != 1:
                raise ValueError(
                    f"{asset_name}: expected one raster band, got {dataset.count}"
                )
            if dataset.crs is None:
                raise ValueError(f"{asset_name}: CRS is missing")
            if dataset.width < 1 or dataset.height < 1:
                raise ValueError(f"{asset_name}: raster dimensions are empty")
            expected_resolution = ASSET_RESOLUTIONS_M.get(asset_name)
            if expected_resolution is None:
                raise ValueError(f"{asset_name}: expected resolution is not configured")
            if any(
                abs(abs(value) - expected_resolution) > 0.01
                for value in (dataset.transform.a, dataset.transform.e)
            ):
                raise ValueError(
                    f"{asset_name}: expected {expected_resolution} m pixels, "
                    f"got {dataset.res}"
                )
            dataset.read(
                1,
                window=Window(0, 0, min(2, dataset.width), min(2, dataset.height)),
            )
            return {
                "path": str(path),
                "bytes": path.stat().st_size,
                "crs": str(dataset.crs),
                "width": dataset.width,
                "height": dataset.height,
                "resolution": [abs(dataset.transform.a), abs(dataset.transform.e)],
                "dtype": dataset.dtypes[0],
                "sha256": sha256(path),
            }
    except rasterio.errors.RasterioError as exc:
        raise ValueError(f"{asset_name}: unreadable raster: {exc}") from exc


def validate_scene_assets(
    paths: dict[str, str | Path],
    asset_names: tuple[str, ...] = REQUIRED_ASSETS,
) -> dict[str, dict[str, Any]]:
    missing = [name for name in asset_names if name not in paths]
    if missing:
        raise ValueError(f"Required scene assets are missing: {', '.join(missing)}")
    return {
        name: validate_raster_asset(Path(paths[name]), name)
        for name in asset_names
    }


def download_scene_assets(
    scene: dict[str, Any],
    raw_directory: Path,
    asset_names: tuple[str, ...] = REQUIRED_ASSETS,
) -> tuple[dict[str, str], dict[str, str]]:
    raw_directory.mkdir(parents=True, exist_ok=True)
    downloads: dict[str, str] = {}
    checksums: dict[str, str] = {}
    missing = [
        asset_name
        for asset_name in asset_names
        if not scene.get("assets", {}).get(asset_name)
    ]
    if missing:
        raise ValueError(
            f"Required scene assets are unavailable: {', '.join(missing)}"
        )

    for asset_name in asset_names:
        href = scene["assets"][asset_name]
        destination = raw_directory / f"{scene['provider_item_id']}-{asset_name}.tif"
        if destination.exists():
            validation = validate_raster_asset(destination, asset_name)
            downloads[asset_name] = str(destination)
            checksums[asset_name] = validation["sha256"]
            continue

        temporary = destination.with_name(
            f".{destination.name}.{uuid4().hex}.part"
        )
        response = None
        try:
            response = get_remote_response(
                SESSION,
                href,
                timeout=(10, 300),
                stream=True,
            )
            response.raise_for_status()
            digest = hashlib.sha256()
            byte_count = 0
            with temporary.open("xb") as stream:
                for block in response.iter_content(chunk_size=1024 * 1024):
                    if block:
                        digest.update(block)
                        byte_count += len(block)
                        stream.write(block)
            content_length = response.headers.get("Content-Length")
            if content_length and byte_count != int(content_length):
                raise ValueError(
                    f"{asset_name}: expected {content_length} bytes, got {byte_count}"
                )
            validation = validate_raster_asset(temporary, asset_name)
            try:
                os.link(temporary, destination)
            except FileExistsError:
                existing = validate_raster_asset(destination, asset_name)
                if existing["sha256"] != digest.hexdigest():
                    raise FileExistsError(
                        f"{destination} appeared during download and differs; "
                        "refusing to overwrite it"
                    )
            downloads[asset_name] = str(destination)
            checksums[asset_name] = digest.hexdigest()
        finally:
            if response is not None:
                response.close()
            temporary.unlink(missing_ok=True)

    validations = validate_scene_assets(downloads, asset_names)
    manifest = {
        "scene_id": scene["id"],
        "provider_item_id": scene["provider_item_id"],
        "acquired_at": scene["acquired_at"],
        "downloaded_at": datetime.now(UTC).isoformat(),
        "assets": downloads,
        "sha256": checksums,
        "validation": validations,
    }
    manifest_path = raw_directory / "manifest.json"
    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            existing_manifest.get("scene_id") != manifest["scene_id"]
            or existing_manifest.get("assets") != downloads
            or existing_manifest.get("sha256") != checksums
        ):
            raise FileExistsError(
                f"{manifest_path} already exists and does not match the validated assets"
            )
    else:
        temporary_manifest = manifest_path.with_name(
            f".{manifest_path.name}.{uuid4().hex}.part"
        )
        try:
            temporary_manifest.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            try:
                os.link(temporary_manifest, manifest_path)
            except FileExistsError:
                existing_manifest = json.loads(
                    manifest_path.read_text(encoding="utf-8")
                )
                if (
                    existing_manifest.get("scene_id") != manifest["scene_id"]
                    or existing_manifest.get("assets") != downloads
                    or existing_manifest.get("sha256") != checksums
                ):
                    raise FileExistsError(
                        f"{manifest_path} appeared during acquisition and differs"
                    )
        finally:
            temporary_manifest.unlink(missing_ok=True)
    return downloads, checksums


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
