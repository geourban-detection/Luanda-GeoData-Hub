from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import pandas as pd
from pyogrio import list_layers, read_dataframe

ROOT = Path(__file__).resolve().parents[1]
PBF = ROOT / "data" / "raw" / "buildings" / "osm" / "angola-latest.osm.pbf"
BOUNDARY = ROOT / "data" / "processed" / "administrative" / "angola-provinces-adm1-2021.geojson"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_and_clip(layer: str, aoi):
    frame = read_dataframe(PBF, layer=layer, bbox=tuple(aoi.total_bounds), read_geometry=True)
    if frame.empty:
        return frame
    frame = frame.set_crs("EPSG:4326", allow_override=True)
    return gpd.clip(frame, aoi)


def save_category(name: str, frame: gpd.GeoDataFrame, filename: str) -> dict:
    destination = ROOT / "data" / "processed" / name
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / filename

    if not frame.empty:
        frame.to_file(path, driver="GPKG")
    return {
        "name": name,
        "path": str(path.relative_to(ROOT)).replace("\\", "/"),
        "feature_count": len(frame),
        "crs": "EPSG:4326",
        "sha256": sha256(path) if path.exists() else "",
        "size_bytes": path.stat().st_size if path.exists() else 0,
    }


def main() -> None:
    if not PBF.exists():
        raise FileNotFoundError(PBF)

    aoi = gpd.read_file(BOUNDARY).to_crs("EPSG:4326")
    available = {name for name, _ in list_layers(PBF)}
    results = []

    buildings = gpd.GeoDataFrame(
        columns=["geometry"],
        geometry="geometry",
        crs="EPSG:4326",
    )
    roads = gpd.GeoDataFrame(columns=["geometry"], geometry="geometry", crs="EPSG:4326")
    waterways = gpd.GeoDataFrame(columns=["geometry"], geometry="geometry", crs="EPSG:4326")
    amenities = gpd.GeoDataFrame(columns=["geometry"], geometry="geometry", crs="EPSG:4326")

    for layer in ("points", "lines", "multilinestrings", "multipolygons"):
        if layer not in available:
            continue
        frame = read_and_clip(layer, aoi)
        if frame.empty:
            continue

        if layer in {"multipolygons"}:
            building_mask = frame["building"].notna() if "building" in frame.columns else False
            if "other_tags" in frame.columns:
                building_mask = building_mask | frame["other_tags"].astype("string").str.contains(
                    '"building"=>"',
                    case=False,
                    regex=False,
                    na=False,
                )
            buildings = gpd.GeoDataFrame(
                frame.loc[building_mask].copy(),
                geometry="geometry",
                crs="EPSG:4326",
            )
        if layer in {"lines", "multilinestrings"}:
            road_match = pd.Series(False, index=frame.index)
            water_match = pd.Series(False, index=frame.index)
            for column in ("highway", "bridge", "railway"):
                if column in frame.columns:
                    road_match = road_match | frame[column].notna()
            for column in ("waterway",):
                if column in frame.columns:
                    water_match = water_match | frame[column].notna()
            if "other_tags" in frame.columns:
                water_match = water_match | frame["other_tags"].astype("string").str.contains(
                    "waterway",
                    case=False,
                    regex=False,
                    na=False,
                )
            roads = gpd.GeoDataFrame(
                pd.concat([roads, frame.loc[road_match]], ignore_index=True),
                geometry="geometry",
                crs="EPSG:4326",
            )
            waterways = gpd.GeoDataFrame(
                pd.concat([waterways, frame.loc[water_match]], ignore_index=True),
                geometry="geometry",
                crs="EPSG:4326",
            )
        if layer == "points":
            amenity_match = pd.Series(False, index=frame.index)
            for column in (
                "amenity", "aeroway", "public_transport", "man_made",
                "shop", "tourism", "historic",
            ):
                if column in frame.columns:
                    amenity_match = amenity_match | frame[column].notna()
            amenities = gpd.GeoDataFrame(
                pd.concat([amenities, frame.loc[amenity_match]], ignore_index=True),
                geometry="geometry",
                crs="EPSG:4326",
            )

    results.append(save_category("buildings/osm", buildings, "angola-buildings.gpkg"))
    results.append(save_category("hydrography/osm", waterways, "angola-waterways.gpkg"))
    results.append(save_category("administrative/infrastructure", roads, "angola-roads.gpkg"))
    results.append(
        save_category(
            "administrative/infrastructure",
            amenities,
            "angola-amenities.gpkg",
        )
    )

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "source": str(PBF.relative_to(ROOT)).replace("\\", "/"),
        "license": "ODbL",
        "attribution": "OpenStreetMap contributors",
        "aoi": str(BOUNDARY.relative_to(ROOT)).replace("\\", "/"),
        "categories": results,
    }
    report_path = ROOT / "docs" / "osm_acquisition.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
