from __future__ import annotations

import argparse
import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import rasterio
import requests
from rasterio.mask import mask
from rasterio.warp import transform_geom

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings
from app.providers.earth_search import normalize_feature

ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "metadata/acquisition_plans/FASE3_1_PILOT_BANDS_MANIFEST.json"
DESTINATION = ROOT / "data/raw/phase3_1_authorized"
REPORT_PATH = ROOT / "metadata/acquisition_plans/FASE3_1_EXECUTION.json"
PLANETARY_COMPUTER_SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _write_report(report: dict[str, Any]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, REPORT_PATH)


def _download_asset(asset: dict[str, Any]) -> dict[str, Any]:
    scene_id = asset["scene_id"]
    band = asset["band"]
    destination = DESTINATION / scene_id / f"{band}.tif"
    temporary = destination.with_suffix(".tif.part")
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.is_file():
        sha256 = _sha256_file(destination)
        status = "already_present_verified_raster"
    else:
        temporary.unlink(missing_ok=True)
        remote_href = asset["asset_href"]
        if asset["provider"] == "planetary-computer":
            signed = requests.get(
                PLANETARY_COMPUTER_SIGN_URL,
                params={"href": remote_href},
                timeout=(10, 60),
            )
            signed.raise_for_status()
            remote_href = signed.json()["href"]
        remote_url = f"/vsicurl/{remote_href}"
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            CPL_VSIL_CURL_CACHE_SIZE="262144",
        ):
            with rasterio.open(remote_url) as source:
                projected_aoi = transform_geom(
                    "EPSG:4326",
                    source.crs,
                    asset["aoi"]["geometry"],
                )
                data, transform = mask(
                    source,
                    [projected_aoi],
                    crop=True,
                    nodata=source.nodata if source.nodata is not None else 0,
                )
                profile = source.profile.copy()
                profile.update(
                    driver="GTiff",
                    width=data.shape[2],
                    height=data.shape[1],
                    transform=transform,
                    compress="deflate",
                    nodata=source.nodata if source.nodata is not None else 0,
                )
                with rasterio.open(temporary, "w", **profile) as output:
                    output.write(data)
                    output.update_tags(**source.tags())
                    output.update_tags(1, **source.tags(1))
                    output.scales = source.scales
                    output.offsets = source.offsets
        os.replace(temporary, destination)
        sha256 = _sha256_file(destination)
        status = "clipped_from_remote_cog_and_verified"

    with rasterio.open(destination) as dataset:
        if dataset.count != 1 or dataset.crs is None or dataset.width < 1 or dataset.height < 1:
            raise ValueError(f"{scene_id} {band}: invalid raster profile")
        if any(
            abs(abs(resolution) - asset["native_resolution_m"]) > 0.01
            for resolution in dataset.res
        ):
            raise ValueError(f"{scene_id} {band}: raster resolution differs from the manifest")
        dataset.read(1, window=((0, 1), (0, 1)))
        profile = {
            "width": dataset.width,
            "height": dataset.height,
            "count": dataset.count,
            "crs": str(dataset.crs),
            "resolution": [abs(value) for value in dataset.res],
        }
    try:
        local_path = destination.relative_to(ROOT).as_posix()
    except ValueError:
        local_path = destination.as_posix()
    return {
        "scene_id": scene_id,
        "band": band,
        "source": asset["asset_href"],
        "source_size_bytes": asset["remote_size_bytes"],
        "source_download_mode": "COG byte-range reads clipped to authorized AOI",
        "local_path": local_path,
        "bytes": destination.stat().st_size,
        "sha256": sha256,
        "status": status,
        "raster_profile": profile,
    }


def _ensure_catalog_scene(repository: CatalogRepository, asset: dict[str, Any]) -> str:
    provider = (
        "earth-search"
        if asset["provider"] == "earth-search/aws"
        else "planetary-computer"
    )
    scene_id = f"{provider}:{asset['scene_id']}"
    if repository.get_scene(scene_id) is not None:
        return scene_id
    if provider != "planetary-computer":
        raise ValueError(f"Authorized scene {scene_id} is missing from the local catalog")

    settings = get_settings()
    item_url = (
        f"{settings.planetary_computer_stac_url.rstrip('/')}/collections/"
        f"sentinel-2-l2a/items/{asset['scene_id']}"
    )
    response = requests.get(item_url, timeout=(10, 60))
    response.raise_for_status()
    scene = normalize_feature(response.json(), source=provider)
    repository.upsert_scenes([scene])
    return scene_id


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute-authorized-assets",
        action="store_true",
        help="download the 12 individually authorized Phase 3.1 assets",
    )
    args = parser.parse_args()
    if not args.execute_authorized_assets:
        parser.error("pass --execute-authorized-assets to start these downloads")

    plan = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    assets = plan.get("assets") or []
    if not plan.get("download_authorized"):
        raise RuntimeError("The manifest does not authorize downloads")
    if len(assets) != 12 or any(
        asset.get("authorization_status") != "authorized" for asset in assets
    ):
        raise RuntimeError(
            "Refusing to download assets outside the authorized 12-asset pilot batch"
        )
    settings = get_settings()
    repository = CatalogRepository(settings.catalog_data_dir / "hub_catalog.sqlite3")

    report: dict[str, Any] = {
        "started_at": datetime.now(UTC).isoformat(),
        "source_manifest": PLAN_PATH.relative_to(ROOT).as_posix(),
        "authorization_scope": (
            "12 individually authorized 20 m assets; execution explicitly requested by the user"
        ),
        "asset_count": len(assets),
        "full_remote_assets_bytes": sum(asset["remote_size_bytes"] for asset in assets),
        "estimated_local_output_bytes": sum(
            asset["estimated_local_size_bytes"] for asset in assets
        ),
        "assets": [],
        "status": "running",
    }
    _write_report(report)
    for asset in assets:
        try:
            result = _download_asset(asset)
            catalog_scene_id = _ensure_catalog_scene(repository, asset)
            repository.register_scene_products(
                catalog_scene_id,
                "original",
                {result["band"]: result["local_path"]},
            )
            scene = repository.get_scene(catalog_scene_id)
            local_bands = sorted((scene.get("products") or {}).get("original", {}))
            scene["local_available_bands"] = local_bands
            scene["readiness_status"] = "acquired_partial"
            repository.upsert_scenes([scene])
            result["catalog_scene_id"] = catalog_scene_id
        except Exception as exc:
            report["status"] = "failed"
            report["failed_asset"] = {"scene_id": asset["scene_id"], "band": asset["band"]}
            report["error"] = str(exc)
            report["failed_at"] = datetime.now(UTC).isoformat()
            _write_report(report)
            raise
        report["assets"].append(result)
        report["completed_local_output_bytes"] = sum(
            item["bytes"] for item in report["assets"]
        )
        _write_report(report)
        print(
            f"{result['status']}: {result['scene_id']} {result['band']} "
            f"({result['bytes']} bytes)"
        )

    report["status"] = "completed"
    report["completed_at"] = datetime.now(UTC).isoformat()
    report["asset_count_completed"] = len(report["assets"])
    report["sha256_recorded"] = True
    _write_report(report)
    print(f"Completed {len(report['assets'])} assets; report: {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
