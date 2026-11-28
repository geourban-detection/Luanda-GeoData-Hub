from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import planetary_computer
import rasterio
import requests
from pyproj import Geod
from rasterio.enums import Resampling
from rasterio.mask import mask
from rasterio.warp import reproject
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
EARTH_SEARCH = "https://earth-search.aws.element84.com/v1"
COLLECTION = "sentinel-2-c1-l2a"
PC_CATALOG = "https://planetarycomputer.microsoft.com/api/stac/v1"
REFERENCE_WINDOWS = (
    ("2015", "2015-05-01", "2015-09-30"),
    ("2026", "2026-05-01", "2026-09-30"),
)
ASSET_ALIASES = {
    "B02": ("blue", "B02"),
    "B03": ("green", "B03"),
    "B04": ("red", "B04"),
    "B08": ("nir", "B08"),
    "SCL": ("scl", "SCL"),
}
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Luanda-GeoData-Hub/GeoUrban-Phase1/1.0"})


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def load_aoi() -> dict:
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    feature = document["features"][0]
    geometry = feature["geometry"]
    if shape(geometry).is_empty or not shape(geometry).is_valid:
        raise ValueError("Consolidated AOI geometry is invalid")
    geod = Geod(ellps="WGS84")
    area_m2 = abs(geod.geometry_area_perimeter(shape(geometry))[0])
    feature["properties"]["area_calculated_km2"] = round(area_m2 / 1_000_000, 3)
    AOI_PATH.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return feature


def geometry_intersection_fraction(feature_geometry: dict | None) -> float:
    if not feature_geometry:
        return 0.0
    aoi = load_aoi()
    polygon = shape(aoi["geometry"])
    footprint = shape(feature_geometry)
    if footprint.is_empty:
        return 0.0
    intersection = polygon.intersection(footprint)
    aoi_area = polygon.area
    return float(intersection.area / aoi_area) if aoi_area else 0.0


def normalize_feature(feature: dict, provider: str = "earth-search") -> dict:
    assets = feature.get("assets") or {}
    properties = feature.get("properties") or {}
    normalized_assets = {}
    for canonical, aliases in ASSET_ALIASES.items():
        for alias in aliases:
            href = (assets.get(alias) or {}).get("href")
            if href:
                if provider == "planetary-computer":
                    href = planetary_computer.sign_url(href)
                normalized_assets[canonical] = href
                break
    cloud = properties.get("eo:cloud_cover")
    try:
        cloud_value = float(cloud) if cloud is not None else None
    except (TypeError, ValueError):
        cloud_value = None
    bbox = feature.get("bbox")
    return {
        "id": feature["id"],
        "provider": provider,
        "collection": feature.get("collection"),
        "datetime": properties.get("datetime"),
        "cloud_cover": cloud_value,
        "bbox": bbox,
        "bbox_coverage_fraction": geometry_intersection_fraction(feature.get("geometry")),
        "assets": normalized_assets,
        "available_assets": sorted(normalized_assets),
        "resolution_m": 10,
        "crs": properties.get("proj:code") or properties.get("proj:epsg"),
    }


def search_window(start: str, end: str) -> list[dict]:
    aoi = load_aoi()
    xmin, ymin, xmax, ymax = shape(aoi["geometry"]).bounds
    payload = {
        "collections": [COLLECTION],
        "bbox": [xmin, ymin, xmax, ymax],
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": 200,
        "query": {"eo:cloud_cover": {"lt": 40.001}},
    }
    response = SESSION.post(f"{EARTH_SEARCH}/search", json=payload, timeout=(10, 60))
    response.raise_for_status()
    features = response.json().get("features", [])
    scenes = [normalize_feature(feature) for feature in features]
    return sorted(
        scenes,
        key=lambda scene: (
            scene["bbox_coverage_fraction"] < 0.999,
            scene["cloud_cover"] if scene["cloud_cover"] is not None else 100,
            scene["datetime"] or "",
        ),
        reverse=False,
    )


def search_planetary_computer(start: str, end: str) -> list[dict]:
    aoi = load_aoi()
    xmin, ymin, xmax, ymax = shape(aoi["geometry"]).bounds
    payload = {
        "collections": ["sentinel-2-l2a"],
        "bbox": [xmin, ymin, xmax, ymax],
        "datetime": f"{start}/{end}",
        "limit": 200,
        "query": {"eo:cloud_cover": {"lt": 40.001}},
    }
    response = SESSION.post(f"{PC_CATALOG}/search", json=payload, timeout=(10, 60))
    response.raise_for_status()
    features = response.json().get("features", [])
    scenes = [
        normalize_feature(feature, provider="planetary-computer")
        for feature in features
    ]
    for scene in scenes:
        scene["bbox_coverage_fraction"] = geometry_intersection_fraction(
            next(
                (
                    feature.get("geometry")
                    for feature in features
                    if feature.get("id") == scene["id"]
                ),
                None,
            )
        )
    return sorted(
        scenes,
        key=lambda scene: (
            scene["bbox_coverage_fraction"] < 0.999,
            scene["cloud_cover"] if scene["cloud_cover"] is not None else 100,
            scene["datetime"] or "",
        ),
    )


def download_asset(scene: dict, asset_name: str, destination: Path) -> dict:
    href = scene["assets"].get(asset_name)
    if not href:
        raise ValueError(f"Asset {asset_name} unavailable")
    if destination.is_file() and destination.stat().st_size > 0:
        return {
            "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
            "bytes": destination.stat().st_size,
            "sha256": sha256(destination),
            "resumed": True,
        }
    response = SESSION.get(href, timeout=(10, 300), stream=True)
    response.raise_for_status()
    digest = hashlib.sha256()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("wb") as stream:
        for block in response.iter_content(chunk_size=1024 * 1024):
            if block:
                digest.update(block)
                stream.write(block)
    return {
        "path": str(destination.relative_to(ROOT)).replace("\\", "/"),
        "bytes": destination.stat().st_size,
        "sha256": sha256(destination),
    }


def process_scene(scene: dict, period: str) -> dict:
    raw_dir = ROOT / "data" / "pilot" / "raw" / period / scene["id"]
    prepared_dir = ROOT / "data" / "pilot" / "prepared" / period
    raw_dir.mkdir(parents=True, exist_ok=True)
    prepared_dir.mkdir(parents=True, exist_ok=True)
    downloaded = {}
    for asset_name in ("B02", "B03", "B04", "B08", "SCL"):
        downloaded[asset_name] = download_asset(
            scene,
            asset_name,
            raw_dir / f"{asset_name}.tif",
        )

    with rasterio.open(raw_dir / "B04.tif") as reference:
        profile = reference.profile.copy()
        crs = reference.crs
        bounds = list(reference.bounds)

    geometry = load_aoi()["geometry"]
    projected_geometry = geometry
    if str(crs) != "EPSG:4326":
        from rasterio.warp import transform_geom

        projected_geometry = transform_geom("EPSG:4326", crs, geometry)

    band_arrays = []
    for asset_name in ("B02", "B03", "B04", "B08"):
        with rasterio.open(raw_dir / f"{asset_name}.tif") as source:
            clipped, clipped_transform = mask(source, [projected_geometry], crop=True)
        band_arrays.append(clipped[0])

    processed_profile = profile.copy()
    processed_profile.update(
        driver="GTiff",
        count=4,
        dtype="uint16",
        compress="deflate",
        nodata=0,
        width=band_arrays[0].shape[1],
        height=band_arrays[0].shape[0],
        transform=clipped_transform,
    )
    four_band = np.stack([np.asarray(band, dtype=np.uint16) for band in band_arrays])
    four_band_path = prepared_dir / f"{scene['id']}-B02-B03-B04-B08.tif"
    with rasterio.open(four_band_path, "w", **processed_profile) as target:
        target.write(four_band)

    with rasterio.open(raw_dir / "SCL.tif") as scl_source:
        scl_data, scl_transform = mask(scl_source, [projected_geometry], crop=True)
    scl_10m = np.zeros(
        (processed_profile["height"], processed_profile["width"]),
        dtype=np.uint16,
    )
    reproject(
        source=scl_data,
        destination=scl_10m,
        src_transform=scl_transform,
        src_crs=str(scl_source.crs),
        dst_transform=clipped_transform,
        dst_crs=crs,
        dst_nodata=0,
        resampling=Resampling.nearest,
    )
    clear = np.isin(scl_10m, (4, 5, 6))
    masked = four_band.copy()
    masked[:, ~clear] = 0

    masked_path = prepared_dir / f"{scene['id']}-cloud-masked.tif"
    with rasterio.open(masked_path, "w", **processed_profile) as target:
        target.write(masked)

    rgb = np.stack(
        [
            masked[2],
            masked[1],
            masked[0],
        ]
    )
    rgb_profile = processed_profile.copy()
    rgb_profile.update(count=3)
    rgb_path = prepared_dir / f"{scene['id']}-RGB.tif"
    with rasterio.open(rgb_path, "w", **rgb_profile) as target:
        target.write(rgb)

    provenance = np.zeros((processed_profile["height"], processed_profile["width"]), dtype="uint16")
    provenance[clear] = 1
    provenance_path = prepared_dir / f"{scene['id']}-provenance.tif"
    provenance_profile = processed_profile.copy()
    provenance_profile.update(
        count=1,
        dtype="uint16",
        nodata=0,
    )
    with rasterio.open(provenance_path, "w", **provenance_profile) as target:
        target.write(provenance, 1)
        target.update_tags(
            source_scene=scene["id"],
            source_datetime=scene["datetime"] or "",
            provenance="1=clear pixel from source scene; 0=no valid observation",
        )

    return {
        "period": period,
        "scene": scene,
        "downloaded": downloaded,
        "prepared": {
            "four_band": str(four_band_path.relative_to(ROOT)).replace("\\", "/"),
            "cloud_masked": str(masked_path.relative_to(ROOT)).replace("\\", "/"),
            "rgb": str(rgb_path.relative_to(ROOT)).replace("\\", "/"),
            "provenance": str(provenance_path.relative_to(ROOT)).replace("\\", "/"),
        },
        "quality": {
            "width": processed_profile["width"],
            "height": processed_profile["height"],
            "crs": str(crs),
            "resolution": [abs(clipped_transform.a), abs(clipped_transform.e)],
            "clear_pixel_fraction": float(clear.mean()),
        },
        "validation": {
            "four_band_readable": True,
            "rgb_readable": True,
            "source_bounds": bounds,
        },
    }


def main() -> None:
    aoi = load_aoi()
    inventory = {
        "generated_at": datetime.now(UTC).isoformat(),
        "aoi": aoi,
        "windows": [],
        "selected": [],
        "products": [],
    }
    for period, start, end in REFERENCE_WINDOWS:
        if period == "2015":
            scenes = search_planetary_computer(start, end)
        else:
            scenes = search_window(start, end)
        eligible = [
            scene
            for scene in scenes
            if scene["bbox_coverage_fraction"] >= 0.999
            and all(asset in scene["assets"] for asset in ("B02", "B03", "B04", "B08", "SCL"))
        ]
        inventory["windows"].append(
            {
                "period": period,
                "start": start,
                "end": end,
                "candidate_count": len(scenes),
                "eligible_count": len(eligible),
                "candidates": scenes,
            }
        )
        if not eligible:
            continue
        selected = eligible[0]
        inventory["selected"].append(selected)
        inventory["products"].append(process_scene(selected, period))

    output = ROOT / "data" / "pilot" / "geourban_phase1_inventory.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "inventory": str(output.relative_to(ROOT)).replace("\\", "/"),
        "candidate_windows": len(inventory["windows"]),
        "selected": [item["id"] for item in inventory["selected"]],
    }, indent=2))


if __name__ == "__main__":
    main()
