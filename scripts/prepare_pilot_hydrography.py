from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "processed" / "hydrography" / "osm" / "luanda-waterways.gpkg"
AOI = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
DESTINATION = ROOT / "data" / "processed" / "hydrography" / "osm" / "geourban-pilot-waterways.gpkg"
PROJECTED_DESTINATION = ROOT / "data" / "processed" / "hydrography" / "osm" / "geourban-pilot-waterways-utm33s.gpkg"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    if not SOURCE.is_file():
        raise FileNotFoundError(SOURCE)
    aoi_document = json.loads(AOI.read_text(encoding="utf-8"))
    aoi = gpd.GeoDataFrame.from_features(aoi_document["features"], crs="EPSG:4326")
    source = gpd.read_file(SOURCE)
    if source.crs is None:
        raise ValueError("Source hydrography CRS is missing")
    source = source.to_crs("EPSG:4326")
    clipped = gpd.clip(source, aoi)
    if clipped.empty:
        clipped = gpd.GeoDataFrame(columns=["osm_id", "name", "waterway", "geometry"], geometry="geometry", crs="EPSG:4326")

    if "waterway" in clipped.columns:
        clipped["category"] = clipped["waterway"].map(
            {
                "river": "mapped_hydrography",
                "stream": "mapped_hydrography",
                "canal": "mapped_artificial_drainage",
                "drain": "mapped_artificial_drainage",
                "ditch": "mapped_artificial_drainage",
                "riverbank": "mapped_hydrography",
            }
        ).fillna("unclassified_feature")
    else:
        clipped["category"] = "unclassified_feature"
    clipped["source"] = "OpenStreetMap"
    clipped["license"] = "ODbL"
    clipped["attribution"] = "OpenStreetMap contributors"
    clipped["validation_status"] = "source_preserved"
    clipped["confidence"] = "cartographic_source"
    clipped["acquired_at"] = datetime.now(UTC).isoformat()

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    clipped.to_file(DESTINATION, driver="GPKG")
    projected = clipped.to_crs("EPSG:32733")
    projected.to_file(PROJECTED_DESTINATION, driver="GPKG")
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "source": str(SOURCE.relative_to(ROOT)).replace("\\", "/"),
        "source_license": "ODbL",
        "attribution": "OpenStreetMap contributors",
        "aoi": str(AOI.relative_to(ROOT)).replace("\\", "/"),
        "dataset": str(DESTINATION.relative_to(ROOT)).replace("\\", "/"),
        "sha256": sha256(DESTINATION),
        "crs": "EPSG:4326",
        "projected_dataset": str(PROJECTED_DESTINATION.relative_to(ROOT)).replace("\\", "/"),
        "projected_sha256": sha256(PROJECTED_DESTINATION),
        "projected_crs": "EPSG:32733",
        "feature_count": len(clipped),
        "categories": clipped["category"].value_counts(dropna=False).to_dict(),
        "geometry_types": clipped.geom_type.value_counts(dropna=False).to_dict(),
        "bounds_epsg4326": [float(value) for value in clipped.total_bounds] if len(clipped) else None,
        "limitations": [
            "Coverage depends on OSM completeness.",
            "No inferred drainage is included.",
            "A missing feature does not prove absence on the ground.",
        ],
    }
    report_path = ROOT / "docs" / "geourban_pilot_hydrography.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
