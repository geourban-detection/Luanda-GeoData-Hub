from __future__ import annotations

import csv
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import planetary_computer
import rasterio
import requests
from rasterio.mask import mask
from rasterio.warp import Resampling, reproject, transform_geom
from shapely.geometry import Polygon, shape

ROOT = Path(__file__).resolve().parents[1]
CATALOG_URL = "https://planetarycomputer.microsoft.com/api/stac/v1/search"
COLLECTION = "sentinel-2-l2a"
YEARS = range(2015, 2027)
MAX_SCENE_CLOUD = 40
MIN_AOI_CLEAR_FRACTION = 0.75
AOI = Polygon(
    [
        (11.66847324400004, -18.039104),
        (24.087885635000077, -18.039104),
        (24.087885635000077, -4.388063364999937),
        (11.66847324400004, -4.388063364999937),
        (11.66847324400004, -18.039104),
    ]
)
BANDS = ("B02", "B03", "B04", "B08")
SCL_CLEAR_CLASSES = (4, 5, 6)
SESSION = requests.Session()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def search_year(year: int) -> list[dict]:
    response = SESSION.post(
        CATALOG_URL,
        json={
            "collections": [COLLECTION],
            "intersects": AOI.__geo_interface__,
            "datetime": f"{year}-05-01/{year}-09-30",
            "limit": 100,
            "query": {"eo:cloud_cover": {"lt": MAX_SCENE_CLOUD}},
            "sortby": [{"field": "datetime", "direction": "desc"}],
        },
        timeout=60,
    )
    response.raise_for_status()
    items = response.json().get("features", [])
    covering = []
    for item in items:
        geometry = shape(item["geometry"])
        coverage = geometry.intersection(AOI).area / AOI.area
        if coverage >= 0.999:
            item["_aoi_coverage"] = coverage
            covering.append(item)
    return sorted(
        covering,
        key=lambda item: float(item["properties"].get("eo:cloud_cover", 100)),
    )


def read_clipped_asset(item: dict, asset_name: str) -> tuple[np.ma.MaskedArray, dict]:
    href = item.get("assets", {}).get(asset_name, {}).get("href")
    if not href:
        raise ValueError(f"{item['id']} does not provide asset {asset_name}")

    signed_href = planetary_computer.sign_url(href)
    with rasterio.Env(
        GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
        GDAL_HTTP_MAX_RETRY="3",
        GDAL_HTTP_RETRY_DELAY="1",
    ):
        with rasterio.open(signed_href) as source:
            projected_aoi = transform_geom(
                "EPSG:4326",
                source.crs,
                AOI.__geo_interface__,
            )
            data, transform = mask(source, [projected_aoi], crop=True, filled=False)
            profile = source.profile.copy()
            profile.update(
                height=data.shape[1],
                width=data.shape[2],
                transform=transform,
            )
    return data, profile


def evaluate_scl(item: dict) -> tuple[float, np.ma.MaskedArray, dict]:
    scl, profile = read_clipped_asset(item, "SCL")
    classes = scl[0]
    inside = ~np.ma.getmaskarray(classes)
    inside &= classes.data != 0
    valid = inside & np.isin(classes.data, SCL_CLEAR_CLASSES)
    total_pixels = int(inside.sum())
    clear_fraction = float(valid.sum() / total_pixels) if total_pixels else 0.0
    return clear_fraction, scl, profile


def write_raster(
    destination: Path,
    data: np.ma.MaskedArray,
    profile: dict,
    nodata: int = 0,
) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    profile.update(
        driver="GTiff",
        count=data.shape[0],
        compress="deflate",
        nodata=nodata,
    )
    output = np.ma.filled(data, nodata)
    with rasterio.open(destination, "w", **profile) as target:
        target.write(output)
    return {
        "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
        "size_bytes": destination.stat().st_size,
        "sha256": sha256(destination),
        "crs": str(profile["crs"]),
        "width": profile["width"],
        "height": profile["height"],
        "resolution": [
            abs(profile["transform"].a),
            abs(profile["transform"].e),
        ],
    }


def acquire_year(year: int) -> dict:
    candidates = search_year(year)
    if not candidates:
        return {
            "year": year,
            "status": "no-full-coverage-scene",
            "message": "No May-September Sentinel-2 scene with full AOI coverage.",
        }

    selected = None
    selected_scl = None
    selected_scl_profile = None
    clear_fraction = 0.0
    rejected = []
    for item in candidates:
        try:
            fraction, scl, scl_profile = evaluate_scl(item)
        except Exception as error:
            rejected.append({"item_id": item["id"], "reason": str(error)})
            continue
        if fraction >= MIN_AOI_CLEAR_FRACTION:
            selected = item
            selected_scl = scl
            selected_scl_profile = scl_profile
            clear_fraction = fraction
            break
        rejected.append(
            {
                "item_id": item["id"],
                "reason": f"AOI clear-pixel fraction {fraction:.4f} below threshold",
            }
        )

    if selected is None or selected_scl is None or selected_scl_profile is None:
        return {
            "year": year,
            "status": "no-scene-passed-local-quality-check",
            "rejected": rejected,
        }

    band_data = []
    band_profile = None
    try:
        for band in BANDS:
            data, profile = read_clipped_asset(selected, band)
            band_data.append(data[0])
            band_profile = profile
    except Exception as error:
        return {
            "year": year,
            "status": "asset-download-error",
            "item_id": selected["id"],
            "error": str(error),
        }

    acquisition_date = selected["properties"]["datetime"][:10]
    base = f"luanda-central-sentinel2-l2a-{year}-{acquisition_date}"
    raw_directory = ROOT / "data" / "raw" / "satellite" / "sentinel-2" / str(year)

    spectral_path = raw_directory / f"{base}-B02-B03-B04-B08.tif"
    scl_path = raw_directory / f"{base}-SCL.tif"
    processed_path = (
        ROOT
        / "data"
        / "processed"
        / "satellite"
        / "sentinel-2"
        / str(year)
        / f"{base}-cloud-masked.tif"
    )
    spectral_record = write_raster(
        spectral_path,
        np.ma.stack(band_data),
        band_profile,
    )
    scl_record = write_raster(scl_path, selected_scl, selected_scl_profile)
    scl_10m = np.zeros(
        (band_profile["height"], band_profile["width"]),
        dtype=selected_scl.dtype,
    )
    reproject(
        source=np.ma.filled(selected_scl[0], 0),
        destination=scl_10m,
        src_transform=selected_scl_profile["transform"],
        src_crs=selected_scl_profile["crs"],
        src_nodata=0,
        dst_transform=band_profile["transform"],
        dst_crs=band_profile["crs"],
        dst_nodata=0,
        resampling=Resampling.nearest,
    )
    clear_mask = np.isin(scl_10m, SCL_CLEAR_CLASSES)
    raw_spectral = np.ma.stack(band_data)
    spectral_mask = np.ma.getmaskarray(raw_spectral)
    cloud_masked_spectral = np.ma.array(
        raw_spectral.data,
        mask=spectral_mask | ~clear_mask[np.newaxis, :, :],
    )
    processed_record = write_raster(
        processed_path,
        cloud_masked_spectral,
        band_profile.copy(),
    )

    record = {
        "year": year,
        "status": "downloaded-and-validated",
        "collection": COLLECTION,
        "item_id": selected["id"],
        "acquisition_datetime": selected["properties"].get("datetime"),
        "catalog_cloud_cover_percent": selected["properties"].get("eo:cloud_cover"),
        "aoi_coverage_fraction": selected["_aoi_coverage"],
        "aoi_clear_pixel_fraction": clear_fraction,
        "aoi_cloud_or_invalid_pixel_fraction": 1 - clear_fraction,
        "aoi_wgs84": AOI.__geo_interface__,
        "bands": list(BANDS),
        "spectral": spectral_record,
        "cloud_masked_spectral": processed_record,
        "scene_classification": {
            **scl_record,
            "source_asset": "SCL",
            "clear_classes": list(SCL_CLEAR_CLASSES),
        },
        "source_asset_urls": {
            band: selected["assets"][band]["href"] for band in (*BANDS, "SCL")
        },
        "rejected_candidates": rejected,
    }
    return record


def update_dataset_inventory(results: list[dict]) -> None:
    csv_path = ROOT / "metadata" / "datasets.csv"
    json_path = ROOT / "metadata" / "datasets.json"
    existing = {}
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8", newline="") as stream:
            existing = {row["id"]: row for row in csv.DictReader(stream)}

    for result in results:
        if result["status"] != "downloaded-and-validated":
            continue
        acquisition_date = result["acquisition_datetime"][:10]
        existing[f"sentinel2-l2a-{result['year']}"] = {
            "id": f"sentinel2-l2a-{result['year']}",
            "name": f"Sentinel-2 L2A {acquisition_date}",
            "category": "satellite",
            "institution": "Copernicus / Microsoft Planetary Computer",
            "source_url": (
                f"https://planetarycomputer.microsoft.com/api/stac/v1/collections/"
                f"{COLLECTION}/items/{result['item_id']}"
            ),
            "license": "Copernicus Sentinel Data Legal Notice",
            "format": "GeoTIFF",
            "resolution": "10 m multispectral; 20 m SCL",
            "crs": "EPSG:32733",
            "temporal_start": acquisition_date,
            "temporal_end": acquisition_date,
            "reference_date": acquisition_date,
            "download_date": datetime.now(UTC).isoformat(),
            "size_bytes": (
                result["spectral"]["size_bytes"]
                + result["scene_classification"]["size_bytes"]
                + result["cloud_masked_spectral"]["size_bytes"]
            ),
            "sha256": result["spectral"]["sha256"],
            "coverage": "Angola national AOI",
            "local_path": result["spectral"]["path"],
            "validation_status": "passed-coverage-and-scl-quality",
            "processing_status": "cloud-masked",
            "observations": (
                f"AOI coverage {result['aoi_coverage_fraction']:.1%}; "
                f"clear SCL pixels {result['aoi_clear_pixel_fraction']:.2%}; "
                f"cloud-masked output: "
                f"{result['cloud_masked_spectral']['path']}"
            ),
        }

    fields = [
        "id", "name", "category", "institution", "source_url", "license",
        "format", "resolution", "crs", "temporal_start", "temporal_end",
        "reference_date", "download_date", "size_bytes", "sha256",
        "coverage", "local_path", "validation_status", "processing_status",
        "observations",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(existing.values())
    json_path.write_text(
        json.dumps(list(existing.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    results = [acquire_year(year) for year in YEARS]
    metadata_directory = ROOT / "metadata"
    metadata_directory.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(UTC).isoformat(),
        "collection": COLLECTION,
        "study_area": {
            "name": "Angola national AOI",
            "geometry": AOI.__geo_interface__,
            "note": (
                "This first time series covers a 0.25 by 0.25 degree sample "
                "within Sentinel tile T33LUL, not the entire province."
            ),
        },
        "selection": {
            "season": "May through September",
            "maximum_catalog_scene_cloud_percent": MAX_SCENE_CLOUD,
            "clear_scl_classes": list(SCL_CLEAR_CLASSES),
            "minimum_local_clear_pixel_fraction": MIN_AOI_CLEAR_FRACTION,
            "spectral_bands": list(BANDS),
        },
        "results": results,
    }
    json_path = metadata_directory / "sentinel2_timeseries.json"
    json_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    update_dataset_inventory(results)

    csv_path = metadata_directory / "sentinel2_timeseries.csv"
    fields = [
        "year",
        "status",
        "item_id",
        "acquisition_datetime",
        "catalog_cloud_cover_percent",
        "aoi_coverage_fraction",
        "aoi_clear_pixel_fraction",
        "spectral_path",
        "cloud_masked_path",
        "scl_path",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for result in results:
            writer.writerow(
                {
                    **{field: result.get(field, "") for field in fields},
                    "spectral_path": result.get("spectral", {}).get("path", ""),
                    "cloud_masked_path": result.get(
                        "cloud_masked_spectral", {}
                    ).get("path", ""),
                    "scl_path": result.get("scene_classification", {}).get("path", ""),
                }
            )

    for result in results:
        print(
            result.get("year"),
            result.get("status"),
            result.get("item_id", ""),
            result.get("aoi_clear_pixel_fraction", ""),
        )
    print(json_path)
    print(csv_path)


if __name__ == "__main__":
    main()
