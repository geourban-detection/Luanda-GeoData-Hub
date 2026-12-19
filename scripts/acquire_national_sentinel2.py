from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import shape

from app.acquisition.clipper import read_clipped_asset, sha256
from app.providers.earth_search import resolve_asset

ROOT = Path(__file__).resolve().parents[1]
BOUNDARIES = ROOT / "data" / "processed" / "administrative" / "angola-provinces-adm1-2021.geojson"
SEARCH_URL = "https://earth-search.aws.element84.com/v1/search"
BANDS = ("B02", "B03", "B04", "B08", "SCL")
REGIONS = (
    ("Huila", "Huíla"),
    ("Bengo-Icolo-e-Bengo", "Bengo"),
    ("Cuanza-Sul", "Cuanza Sul"),
)
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Angola-GeoData-Hub/1.0"})


def province_feature(frame: gpd.GeoDataFrame, label: str) -> dict:
    matches = frame[frame["shapeName"].str.contains(label, case=False, na=False)]
    if matches.empty:
        raise RuntimeError(f"Province boundary not found: {label}")
    row = matches.iloc[0]
    geometry = shape(row.geometry.__geo_interface__)
    return {
        "type": "Feature",
        "properties": {
            "id": f"angola-{label.lower().replace(' ', '-')}",
            "shapeName": row["shapeName"],
        },
        "geometry": geometry.__geo_interface__,
    }


def search_best(feature: dict, year: int) -> dict:
    geometry = shape(feature["geometry"])
    response = SESSION.post(
        SEARCH_URL,
        json={
            "collections": ["sentinel-2-c1-l2a"],
            "intersects": geometry.__geo_interface__,
            "datetime": f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z",
            "limit": 100,
            "query": {"eo:cloud_cover": {"lt": 40}},
            "sortby": [{"field": "properties.datetime", "direction": "desc"}],
        },
        timeout=(10, 90),
    )
    response.raise_for_status()
    candidates = response.json().get("features", [])
    candidates = [
        item for item in candidates
        if item.get("geometry")
        and all(
            item.get("assets", {}).get(name)
            for name in ("blue", "green", "red", "nir", "scl")
        )
    ]
    if not candidates:
        province = feature["properties"]["shapeName"]
        raise RuntimeError(f"No suitable {year} scene found for {province}")
    candidates.sort(
        key=lambda item: (
            float((item.get("properties") or {}).get("eo:cloud_cover", 100)),
            str((item.get("properties") or {}).get("datetime", "")),
        )
    )
    return candidates[0]


def main() -> dict:
    frame = gpd.read_file(BOUNDARIES).to_crs("EPSG:4326")
    report = {"generated_at": datetime.now(UTC).isoformat(), "regions": []}
    for region_id, boundary_name in REGIONS:
        feature = province_feature(frame, boundary_name)
        scene = search_best(feature, 2025)
        scene_id = str(scene["id"])
        year = str((scene.get("properties") or {}).get("datetime", "2025")[:4])
        directory = ROOT / "data" / "national" / "sentinel2" / year / scene_id
        raw_directory = directory / "raw"
        raw_directory.mkdir(parents=True, exist_ok=True)
        band_records = {}
        failures = []
        for band in BANDS:
            asset = resolve_asset(scene, band)
            if asset is None:
                failures.append(f"{band}: asset unavailable")
                continue
            try:
                band_records[band] = read_clipped_asset(
                    asset["href"],
                    feature["geometry"],
                    raw_directory / f"{band}.tif",
                    {
                        "scene_id": scene_id,
                        "provider": "earth-search",
                        "asset_name": asset["asset_name"],
                        "source_href": asset["href"],
                        "aoi_id": feature["properties"]["id"],
                        "processing_baseline": scene.get("properties", {}).get(
                            "s2:processing_baseline"
                        ),
                        "quantification_value": scene.get("properties", {}).get(
                            "s2:reflectance_scale"
                        ),
                        "boa_add_offset": scene.get("properties", {}).get(
                            "s2:boa_add_offset"
                        ),
                        "raster_bands": asset["raster_bands"],
                    },
                )
            except Exception as exc:
                failures.append(f"{band}: {exc}")
        metadata_path = directory / "metadata.json"
        metadata_path.write_text(
            json.dumps(
                {
                    "region_id": region_id,
                    "province": feature["properties"]["shapeName"],
                    "scene_id": scene_id,
                    "provider": "earth-search",
                    "datetime": scene.get("properties", {}).get("datetime"),
                    "cloud_cover": scene.get("properties", {}).get("eo:cloud_cover"),
                    "collection": scene.get("collection"),
                    "aoi": feature,
                    "bands": band_records,
                },
                ensure_ascii=False,
                indent=2,
            ) + "\n",
            encoding="utf-8",
        )
        report["regions"].append(
            {
                "region_id": region_id,
                "province": feature["properties"]["shapeName"],
                "scene_id": scene_id,
                "status": "completed" if not failures else "partial",
                "directory": str(directory.relative_to(ROOT)).replace("\\", "/"),
                "failures": failures,
                "band_sha256": {
                    band: sha256(raw_directory / f"{band}.tif")
                    for band in band_records
                },
            }
        )

    report_path = ROOT / "data" / "national" / "sentinel2_acquisition_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    main()
