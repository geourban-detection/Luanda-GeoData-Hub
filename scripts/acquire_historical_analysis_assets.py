from __future__ import annotations

import argparse
import hashlib
import json
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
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
AOI_PATH = ROOT / "data/geourban/aoi-central-luanda-pilot.geojson"
REPORT_PATH = ROOT / "metadata/acquisition_plans/FASE3_2_SERIES_EXECUTION.json"
OUTPUT = ROOT / "data/geourban/imagery/sentinel2"
PC_SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"
BANDS = ("B02", "B03", "B04", "B08", "B11", "SCL")
SCENES = (
    ("earth-search", "S2A_T33LUL_20210525T092806_L2A"),
    ("planetary-computer", "S2B_MSIL2A_20220604T090559_R050_T33LUL_20240630T011858"),
    ("planetary-computer", "S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818"),
    ("planetary-computer", "S2B_MSIL2A_20240802T090559_R050_T33LUL_20240802T121248"),
    ("planetary-computer", "S2C_MSIL2A_20250901T090611_R050_T33LUL_20250901T150013"),
)
ASSET_ALIASES = {
    "B02": ("B02", "blue"),
    "B03": ("B03", "green"),
    "B04": ("B04", "red"),
    "B08": ("B08", "nir"),
    "B11": ("B11", "swir16"),
    "SCL": ("SCL", "scl"),
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _write_report(report: dict[str, Any]) -> None:
    temporary = REPORT_PATH.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, REPORT_PATH)


def _get_scene(source: str, item_id: str) -> dict[str, Any]:
    settings = get_settings()
    if source == "earth-search":
        url = (
            f"{settings.earth_search_url.rstrip('/')}/collections/"
            f"sentinel-2-c1-l2a/items/{item_id}"
        )
    else:
        url = (
            f"{settings.planetary_computer_stac_url.rstrip('/')}/collections/"
            f"sentinel-2-l2a/items/{item_id}"
        )
    response = requests.get(url, timeout=(10, 60))
    response.raise_for_status()
    return normalize_feature(response.json(), source=source)


def _asset_href(scene: dict[str, Any], band: str) -> str:
    assets = scene.get("assets") or {}
    for name in ASSET_ALIASES[band]:
        if assets.get(name):
            return assets[name]
    raise ValueError(f"STAC item {scene['id']} is missing {band}")


def _clip_asset(
    scene: dict[str, Any], band: str, href: str, geometry: dict[str, Any]
) -> dict[str, Any]:
    item_id = scene["provider_item_id"]
    acquired_date = scene["acquired_date"]
    directory = OUTPUT / acquired_date[:4] / item_id / "raw"
    destination = directory / f"{band}.tif"
    directory.mkdir(parents=True, exist_ok=True)
    if not destination.is_file():
        temporary = destination.with_suffix(".tif.part")
        temporary.unlink(missing_ok=True)
        source_href = href
        if scene["source"] == "planetary-computer":
            signed = requests.get(
                PC_SIGN_URL,
                params={"href": href},
                timeout=(10, 60),
            )
            signed.raise_for_status()
            source_href = signed.json()["href"]
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            CPL_VSIL_CURL_CACHE_SIZE="16777216",
            CPL_VSIL_CURL_CHUNK_SIZE="1048576",
            GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
            GDAL_HTTP_TIMEOUT="30",
            GDAL_HTTP_MAX_RETRY="2",
            GDAL_HTTP_RETRY_DELAY="2",
        ):
            with rasterio.open(f"/vsicurl/{source_href}") as raster:
                projected = transform_geom("EPSG:4326", raster.crs, geometry)
                data, transform = mask(
                    raster,
                    [projected],
                    crop=True,
                    nodata=raster.nodata if raster.nodata is not None else 0,
                )
                profile = raster.profile.copy()
                profile.update(
                    driver="GTiff",
                    width=data.shape[2],
                    height=data.shape[1],
                    transform=transform,
                    compress="deflate",
                    nodata=raster.nodata if raster.nodata is not None else 0,
                )
                with rasterio.open(temporary, "w", **profile) as output:
                    output.write(data)
                    output.update_tags(**raster.tags())
                    output.update_tags(1, **raster.tags(1))
                    output.scales = raster.scales
                    output.offsets = raster.offsets
        os.replace(temporary, destination)
        status = "clipped_from_remote_cog"
    else:
        status = "already_present_verified"

    with rasterio.open(destination) as raster:
        expected_resolution = 20 if band in {"B11", "SCL"} else 10
        actual_resolution = [abs(value) for value in raster.res]
        if (
            raster.count != 1
            or raster.crs is None
            or actual_resolution != [expected_resolution, expected_resolution]
        ):
            raise ValueError(f"Invalid raster profile for {item_id}/{band}: {raster.profile}")
        raster.read(1, window=((0, 1), (0, 1)))
        profile = {
            "width": raster.width,
            "height": raster.height,
            "crs": str(raster.crs),
            "resolution": actual_resolution,
            "dtype": raster.dtypes[0],
        }
    return {
        "scene_id": scene["id"],
        "item_id": item_id,
        "acquired_at": scene["acquired_at"],
        "band": band,
        "source": scene["source"],
        "href": href,
        "local_path": destination.relative_to(ROOT).as_posix(),
        "bytes": destination.stat().st_size,
        "sha256": _sha256(destination),
        "status": status,
        "raster_profile": profile,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute-historical-series",
        action="store_true",
        help="acquire analysis bands and SCL for the five annual Sentinel-2 scenes",
    )
    args = parser.parse_args()
    if not args.execute_historical_series:
        parser.error("pass --execute-historical-series to execute the planned annual series")

    aoi = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    geometry = aoi["features"][0]["geometry"]
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )
    jobs = []
    scene_records = []
    for provider, item_id in SCENES:
        scene = _get_scene(provider, item_id)
        stored = repository.get_scene(scene["id"])
        scene = {**(stored or {}), **scene}
        repository.upsert_scenes([scene])
        item_name = scene["provider_item_id"]
        year = scene["acquired_date"][:4]
        scene_directory = OUTPUT / year / item_name
        scene_directory.mkdir(parents=True, exist_ok=True)
        baseline = (scene.get("satellite_metadata") or {}).get("s2:processing_baseline")
        metadata = {
            "scene_id": scene["id"],
            "collection": scene.get("collection"),
            "datetime": scene.get("acquired_at"),
            "processing_baseline": baseline,
            "quantification_value": 10000,
            "boa_add_offset": -1000,
            "radiometric_metadata_source": (
                "FASE3_0_DATA_GAP_ANALYSIS: official product XML validation"
            ),
            "bands": {
                band: {"quantification_value": 10000, "boa_add_offset": -1000}
                for band in BANDS
                if band != "SCL"
            },
        }
        (scene_directory / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        report_scene = {
            "scene_id": scene["id"],
            "provider_item_id": item_name,
            "acquired_date": scene["acquired_date"],
            "directory": scene_directory.relative_to(ROOT).as_posix(),
            "source": provider,
        }
        scene_records.append(report_scene)
        for band in BANDS:
            jobs.append((scene, band, _asset_href(scene, band)))

    report: dict[str, Any] = {
        "started_at": datetime.now(UTC).isoformat(),
        "status": "running",
        "authorization_scope": (
            "User explicitly requested completion of the historical analysis series"
        ),
        "series_dates": [scene["acquired_date"] for scene in scene_records],
        "scene_count": len(scene_records),
        "bands_per_scene": list(BANDS),
        "scenes": scene_records,
        "aoi": AOI_PATH.relative_to(ROOT).as_posix(),
        "assets": [],
        "failed_assets": [],
    }
    _write_report(report)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            pool.submit(_clip_asset, scene, band, href, geometry): (scene, band)
            for scene, band, href in jobs
        }
        for future in as_completed(futures):
            scene, band = futures[future]
            try:
                asset = future.result()
            except Exception as exc:
                failure = {
                    "scene_id": scene["id"],
                    "band": band,
                    "error": f"{type(exc).__name__}: {exc}",
                }
                report["failed_assets"].append(failure)
                _write_report(report)
                print(f"failed: {scene['id']} {band}: {failure['error']}")
                continue
            repository.register_scene_products(
                scene["id"], "original", {band: asset["local_path"]}
            )
            stored = repository.get_scene(scene["id"])
            assert stored is not None
            stored["local_available_bands"] = sorted(stored["products"]["original"])
            stored["readiness_status"] = "acquired_partial"
            repository.upsert_scenes([stored])
            report["assets"].append(asset)
            report["completed_local_output_bytes"] = sum(
                item["bytes"] for item in report["assets"]
            )
            _write_report(report)
            print(
                f"{asset['status']}: {asset['scene_id']} {band} "
                f"({asset['bytes']} bytes)"
            )

    report["status"] = "completed" if not report["failed_assets"] else "partial"
    report["asset_count_completed"] = len(report["assets"])
    report["asset_count_failed"] = len(report["failed_assets"])
    report["completed_at"] = datetime.now(UTC).isoformat()
    _write_report(report)
    print(f"Completed {len(report['assets'])} analysis assets")


if __name__ == "__main__":
    main()
