from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rio_cogeo.cogeo import cog_translate, cog_validate

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data" / "pilot" / "geourban_phase1_inventory.json"


def sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def validate_raster(path: Path) -> dict:
    with rasterio.open(path) as dataset:
        data = dataset.read(masked=True)
        valid = data.compressed()
        return {
            "path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "driver": dataset.driver,
            "crs": str(dataset.crs),
            "count": dataset.count,
            "width": dataset.width,
            "height": dataset.height,
            "resolution": [abs(dataset.transform.a), abs(dataset.transform.e)],
            "bounds": list(dataset.bounds),
            "dtype": dataset.dtypes[0],
            "nodata": dataset.nodata,
            "overviews": [dataset.overviews(index) for index in range(1, dataset.count + 1)],
            "sample_valid_fraction": float(valid.size / data.size) if data.size else 0.0,
            "tags": dict(dataset.tags()),
        }


def create_preview(rgb_path: Path, output_path: Path) -> dict:
    with rasterio.open(rgb_path) as dataset:
        bands = dataset.read([1, 2, 3], masked=True)
        stretch = []
        for band in bands:
            values = band.compressed()
            if values.size:
                low = float(np.percentile(values, 2))
                high = float(np.percentile(values, 98))
                if high <= low:
                    high = low + 1
                stretched = np.ma.clip((band.astype("float32") - low) * 255 / (high - low), 0, 255)
                stretch.append(stretched.filled(0).astype("uint8"))
            else:
                stretch.append(np.zeros((dataset.height, dataset.width), dtype="uint8"))
    rgb = np.dstack(stretch)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb, "RGB").save(output_path)
    return {
        "path": str(output_path.relative_to(ROOT)).replace("\\", "/"),
        "bytes": output_path.stat().st_size,
    }


def main() -> None:
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    report = {
        "generated_at": inventory["generated_at"],
        "aoi": inventory["aoi"],
        "reference_windows": inventory["windows"],
        "selected": [],
        "raster_validation": [],
        "cogs": [],
        "previews": [],
        "compatibility": {},
    }

    records = []
    for product in inventory["products"]:
        scene = product["scene"]
        selected_record = {
            "period": product["period"],
            "provider": scene["provider"],
            "scene_id": scene["id"],
            "datetime": scene["datetime"],
            "cloud_cover": scene["cloud_cover"],
            "bbox_coverage_fraction": scene["bbox_coverage_fraction"],
        }
        report["selected"].append(selected_record)

        raster_paths = []
        for kind in ("four_band", "cloud_masked", "rgb", "provenance"):
            relative = product["prepared"][kind]
            raster_paths.append(ROOT / relative)
        for raw_asset in product["downloaded"].values():
            raster_paths.append(ROOT / raw_asset["path"])

        for raster_path in raster_paths:
            if raster_path.is_file():
                report["raster_validation"].append(validate_raster(raster_path))

        rgb_path = ROOT / product["prepared"]["rgb"]
        preview_path = (
            ROOT
            / "data"
            / "pilot"
            / "previews"
            / f"{product['period']}-RGB.png"
        )
        report["previews"].append(create_preview(rgb_path, preview_path))

        cog_path = (
            ROOT
            / "data"
            / "pilot"
            / "cog"
            / f"{product['period']}-RGB-cog.tif"
        )
        cog_path.parent.mkdir(parents=True, exist_ok=True)
        cog_translate(
            rgb_path,
            cog_path,
            {"driver": "GTiff", "compress": "DEFLATE", "blockxsize": 512, "blockysize": 512},
            indexes=[1, 2, 3],
            nodata=0,
            use_cog_driver=True,
            quiet=True,
        )
        is_valid, errors, warnings = cog_validate(str(cog_path), quiet=True)
        report["cogs"].append({
            "source": str(rgb_path.relative_to(ROOT)).replace("\\", "/"),
            "cog": str(cog_path.relative_to(ROOT)).replace("\\", "/"),
            "bytes": cog_path.stat().st_size,
            "sha256": sha256(cog_path),
            "valid": is_valid,
            "errors": errors,
            "warnings": warnings,
        })
        records.append((product["period"], rgb_path))

    if len(records) == 2:
        descriptors = {}
        for period, raster_path in records:
            with rasterio.open(raster_path) as dataset:
                descriptors[period] = {
                    "crs": str(dataset.crs),
                    "width": dataset.width,
                    "height": dataset.height,
                    "resolution": [abs(dataset.transform.a), abs(dataset.transform.e)],
                    "bounds": list(dataset.bounds),
                    "count": dataset.count,
                }
        report["compatibility"] = {
            "same_crs": descriptors["2015"]["crs"] == descriptors["2026"]["crs"],
            "same_dimensions": (
                (descriptors["2015"]["width"], descriptors["2015"]["height"])
                == (descriptors["2026"]["width"], descriptors["2026"]["height"])
            ),
            "same_resolution": (
                descriptors["2015"]["resolution"] == descriptors["2026"]["resolution"]
            ),
            "same_bounds": descriptors["2015"]["bounds"] == descriptors["2026"]["bounds"],
            "descriptors": descriptors,
        }

    output = ROOT / "data" / "pilot" / "geourban_phase1_validation.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(output.relative_to(ROOT)).replace("\\", "/"),
        "selected": len(report["selected"]),
        "raster_count": len(report["raster_validation"]),
        "cog_count": len(report["cogs"]),
        "cogs_valid": sum(bool(item["valid"]) for item in report["cogs"]),
    }, indent=2))


if __name__ == "__main__":
    main()
