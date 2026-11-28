from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import rasterio

from app.acquisition.clipper import read_clipped_asset, sha256
from app.providers import earth_search
from app.providers import planetary_computer

ROOT = Path(__file__).resolve().parents[2]
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
AUTHORIZED_SCENES = (
    (
        "earth-search",
        "S2A_T33LUL_20200719T092922_L2A",
        "2020",
    ),
    (
        "planetary-computer",
        "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
        "2022",
    ),
)
BANDS = ("B02", "B03", "B04", "B08", "SCL")


def load_aoi() -> dict:
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    return document["features"][0]


def provider_for(name: str):
    if name == "earth-search":
        return earth_search
    if name == "planetary-computer":
        return planetary_computer
    raise ValueError(f"Unsupported provider: {name}")


def pilot_directory(provider: str, year: str, scene_id: str) -> Path:
    return (
        ROOT
        / "data"
        / "geourban"
        / "imagery"
        / "sentinel2"
        / year
        / scene_id
    )


def validate_clip(path: Path, asset_name: str) -> dict[str, Any]:
    with rasterio.open(path) as source:
        if source.count != 1:
            raise ValueError(
                f"{asset_name}: expected one raster band, got {source.count}"
            )
        data = source.read(1)
        stats = {
            "band": asset_name,
            "path": str(path),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "crs": str(source.crs),
            "width": source.width,
            "height": source.height,
            "resolution": [
                abs(source.transform.a),
                abs(source.transform.e),
            ],
            "dtype": str(source.dtypes[0]),
            "nodata": source.nodata,
            "bounds": list(source.bounds),
            "minimum": int(data.min()) if data.size else None,
            "maximum": int(data.max()) if data.size else None,
        }
    return stats


def run_pilot() -> dict[str, Any]:
    aoi_feature = load_aoi()
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "aoi_id": aoi_feature["properties"]["id"],
        "aoi_path": str(AOI_PATH.relative_to(ROOT)).replace("\\", "/"),
        "scenes": [],
        "acquisitions_started": True,
        "scope": "exactly-two-authorized-scenes",
    }
    for provider_name, scene_id, year in AUTHORIZED_SCENES:
        provider = provider_for(provider_name)
        feature = provider.get_feature(scene_id)
        scene_report: dict[str, Any] = {
            "scene_id": scene_id,
            "provider": provider_name,
            "year": year,
            "status": "pending",
        }
        if feature is None:
            scene_report["status"] = "failed"
            scene_report["error"] = "Authorized scene not found at provider"
            report["scenes"].append(scene_report)
            continue

        properties = feature.get("properties") or {}
        processing_baseline = (
            properties.get("s2:processing_baseline")
            or properties.get("processing_baseline")
        )
        quantification_value = (
            properties.get("sentinel2:quantification_value")
            or properties.get("raster:quantification")
        )
        boa_add_offset = properties.get("s2:boa_add_offset")

        directory = pilot_directory(provider_name, year, scene_id)
        raw_directory = directory / "raw"
        raw_directory.mkdir(parents=True, exist_ok=True)
        band_records = {}
        failures = []
        for band_name in BANDS:
            asset = provider.resolve_asset(feature, band_name)
            if asset is None:
                failures.append(f"{band_name}: remote asset unavailable")
                continue
            destination = raw_directory / f"{band_name}.tif"
            try:
                metadata = read_clipped_asset(
                    asset["href"],
                    aoi_feature["geometry"],
                    destination,
                    {
                        "scene_id": scene_id,
                        "provider": provider_name,
                        "asset_name": asset["asset_name"],
                        "source_href": asset["href"],
                        "aoi_id": aoi_feature["properties"]["id"],
                        "processing_baseline": processing_baseline,
                        "quantification_value": quantification_value,
                        "boa_add_offset": boa_add_offset,
                        "raster_bands": asset["raster_bands"],
                    },
                )
                metadata["validated"] = True
                metadata["validation"] = validate_clip(destination, band_name)
                band_records[band_name] = metadata
            except Exception as exc:
                failures.append(f"{band_name}: {exc}")

        metadata_path = directory / "metadata.json"
        metadata_path.write_text(
            json.dumps(
                {
                    "scene_id": scene_id,
                    "provider": provider_name,
                    "datetime": properties.get("datetime"),
                    "processing_baseline": processing_baseline,
                    "quantification_value": quantification_value,
                    "boa_add_offset": boa_add_offset,
                    "collection": feature.get("collection"),
                    "platform": properties.get("platform")
                    or properties.get("constellation"),
                    "aoi": aoi_feature,
                    "bands": band_records,
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        acquisition_path = directory / "acquisition.json"
        acquisition_path.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(UTC).isoformat(),
                    "scene_id": scene_id,
                    "provider": provider_name,
                    "requested_assets": list(BANDS),
                    "completed_assets": list(band_records),
                    "failed_assets": failures,
                    "status": "completed" if not failures else "partial",
                    "spectral_values_preserved": True,
                    "scl_native_resolution": "20 m",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        scene_report["status"] = "completed" if not failures else "partial"
        scene_report["directory"] = str(directory.relative_to(ROOT)).replace(
            "\\",
            "/",
        )
        scene_report["band_records"] = band_records
        scene_report["failures"] = failures
        report["scenes"].append(scene_report)

    report_path = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    report["report_path"] = str(report_path.relative_to(ROOT)).replace("\\", "/")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return report


if __name__ == "__main__":
    run_pilot()
