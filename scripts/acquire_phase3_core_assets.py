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

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data/geourban/aoi-central-luanda-pilot.geojson"
OUT_DIR = ROOT / "data/geourban/imagery/sentinel2"
REPORT_PATH = ROOT / "metadata/acquisition_plans/FASE3_CORE_EXECUTION.json"
SCENES = (
    "earth-search:S2A_T33LUL_20200719T092922_L2A",
    "planetary-computer:S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
)
BANDS = ("B02", "B03", "B04", "B08", "SCL")
PC_SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_report(report: dict[str, Any]) -> None:
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    temp = REPORT_PATH.with_suffix(".json.tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, REPORT_PATH)


def resolve_href(source: str, href: str) -> str:
    if source != "planetary-computer":
        return href
    response = requests.get(PC_SIGN_URL, params={"href": href}, timeout=(10, 60))
    response.raise_for_status()
    return response.json()["href"]


def clip_asset(scene_id: str, band: str, href: str, source: str, geometry: dict) -> dict:
    item_id = scene_id.split(":", 1)[-1]
    year = item_id.split("_")[2][:4]
    destination = OUT_DIR / year / item_id / "raw" / f"{band}.tif"
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        status = "already_present_verified"
    else:
        temporary = destination.with_suffix(".tif.part")
        temporary.unlink(missing_ok=True)
        signed_href = resolve_href(source, href)
        with rasterio.Env(
            GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
            CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
            CPL_VSIL_CURL_CACHE_SIZE="16777216",
            GDAL_HTTP_MULTIRANGE="YES",
            GDAL_HTTP_MERGE_CONSECUTIVE_RANGES="YES",
            GDAL_HTTP_TIMEOUT="60",
            GDAL_HTTP_MAX_RETRY="3",
            GDAL_HTTP_RETRY_DELAY="2",
        ):
            with rasterio.open(f"/vsicurl/{signed_href}") as raster:
                projected = transform_geom("EPSG:4326", raster.crs, geometry)
                values, transform = mask(
                    raster,
                    [projected],
                    crop=True,
                    nodata=raster.nodata if raster.nodata is not None else 0,
                )
                profile = raster.profile.copy()
                profile.update(
                    driver="GTiff",
                    width=values.shape[2],
                    height=values.shape[1],
                    transform=transform,
                    compress="deflate",
                    nodata=raster.nodata if raster.nodata is not None else 0,
                )
                with rasterio.open(temporary, "w", **profile) as output:
                    output.write(values)
                    output.update_tags(**raster.tags())
                    output.update_tags(1, **raster.tags(1))
                    output.scales = raster.scales
                    output.offsets = raster.offsets
        os.replace(temporary, destination)
        status = "clipped_from_remote_cog"

    with rasterio.open(destination) as raster:
        if raster.count != 1 or raster.crs is None or raster.width < 1 or raster.height < 1:
            raise ValueError(f"Invalid raster: {scene_id}/{band}")
        raster.read(1, window=((0, 1), (0, 1)))
        profile = {
            "width": raster.width,
            "height": raster.height,
            "crs": str(raster.crs),
            "resolution": [abs(value) for value in raster.res],
            "dtype": raster.dtypes[0],
        }
    return {
        "scene_id": scene_id,
        "band": band,
        "source": source,
        "href": href,
        "local_path": destination.relative_to(ROOT).as_posix(),
        "bytes": destination.stat().st_size,
        "sha256": sha256(destination),
        "status": status,
        "raster_profile": profile,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--execute-pilot-assets",
        action="store_true",
        help="acquire B02/B03/B04/B08 and SCL for the two existing pilot scenes",
    )
    args = parser.parse_args()
    if not args.execute_pilot_assets:
        parser.error("pass --execute-pilot-assets to start pilot asset acquisition")

    aoi_doc = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    feature = aoi_doc["features"][0] if "features" in aoi_doc else aoi_doc
    geometry = feature["geometry"]
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )
    report: dict[str, Any] = {
        "started_at": datetime.now(UTC).isoformat(),
        "authorization_scope": "User authorized continuation of the existing two-scene pilot",
        "aoi": AOI_PATH.relative_to(ROOT).as_posix(),
        "scene_count": len(SCENES),
        "bands_per_scene": list(BANDS),
        "scenes": [],
        "assets": [],
        "status": "running",
    }
    write_report(report)
    jobs = []
    for scene_id in SCENES:
        scene = repository.get_scene(scene_id)
        if scene is None:
            raise ValueError(f"Scene is missing from catalog: {scene_id}")
        item_id = scene["provider_item_id"]
        acquired_year = (scene.get("acquired_date") or scene["acquired_at"][:10])[:4]
        scene_directory = OUT_DIR / acquired_year / item_id
        raw_directory = scene_directory / "raw"
        raw_directory.mkdir(parents=True, exist_ok=True)
        metadata = {
            "scene_id": scene_id,
            "collection": scene.get("collection"),
            "datetime": scene.get("acquired_at"),
            "processing_baseline": (scene.get("satellite_metadata") or {}).get(
                "s2:processing_baseline"
            ),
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
        report["scenes"].append(
            {
                "scene_id": scene_id,
                "provider_item_id": item_id,
                "directory": scene_directory.relative_to(ROOT).as_posix(),
                "source": scene["source"],
            }
        )
        for band in BANDS:
            href = (scene.get("assets") or {}).get(band)
            if not href:
                raise ValueError(f"Scene {scene_id} has no source asset for {band}")
            jobs.append((scene_id, band, href, scene["source"]))

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            pool.submit(clip_asset, scene_id, band, href, source, geometry): (
                scene_id,
                band,
            )
            for scene_id, band, href, source in jobs
        }
        for future in as_completed(futures):
            scene_id, band = futures[future]
            record = future.result()
            repository.register_scene_products(
                scene_id, "original", {band: record["local_path"]}
            )
            report["assets"].append(record)
            report["completed_local_output_bytes"] = sum(
                item["bytes"] for item in report["assets"]
            )
            write_report(report)
            print(f"{record['status']}: {scene_id} {band} ({record['bytes']} bytes)")

    report["status"] = "completed"
    report["asset_count_completed"] = len(report["assets"])
    report["completed_at"] = datetime.now(UTC).isoformat()
    write_report(report)
    print(f"Completed {len(report['assets'])} assets")


if __name__ == "__main__":
    main()
