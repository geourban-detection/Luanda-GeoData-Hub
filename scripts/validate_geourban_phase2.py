from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rio_cogeo.cogeo import cog_translate, cog_validate

ROOT = Path(__file__).resolve().parents[1]
COMPOSITE_REPORT = ROOT / "data" / "phase2" / "composites_2020_2025.json"


def sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def preview(rgb_path: Path, output_path: Path) -> dict:
    with rasterio.open(rgb_path) as dataset:
        bands = dataset.read(masked=True)
        stretch = []
        for band in bands:
            values = band.compressed()
            if values.size:
                low = float(np.percentile(values, 2))
                high = float(np.percentile(values, 98))
                if high <= low:
                    high = low + 1
                stretched = np.ma.clip(
                    (band.astype("float32") - low) * 255 / (high - low),
                    0,
                    255,
                )
                stretch.append(stretched.filled(0).astype("uint8"))
            else:
                stretch.append(
                    np.zeros((dataset.height, dataset.width), dtype="uint8")
                )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.dstack(stretch), "RGB").save(output_path)
    return {
        "path": str(output_path.relative_to(ROOT)).replace("\\", "/"),
        "bytes": output_path.stat().st_size,
    }


def raster_validation(path: Path) -> dict:
    with rasterio.open(path) as dataset:
        data = dataset.read(masked=True)
        valid = data.compressed()
        return {
            "path": str(path.relative_to(ROOT)).replace("\\", "/"),
            "bytes": path.stat().st_size,
            "sha256": sha256(path),
            "crs": str(dataset.crs),
            "width": dataset.width,
            "height": dataset.height,
            "count": dataset.count,
            "resolution": [abs(dataset.transform.a), abs(dataset.transform.e)],
            "bounds": list(dataset.bounds),
            "dtype": dataset.dtypes[0],
            "nodata": dataset.nodata,
            "valid_fraction": (
                float(valid.size / data.size) if data.size else 0.0
            ),
        }


def main() -> None:
    composite_report = json.loads(COMPOSITE_REPORT.read_text(encoding="utf-8"))
    validation = {
        "generated_at": composite_report["generated_at"],
        "composites": composite_report,
        "rasters": [],
        "cogs": [],
        "previews": [],
    }
    for year in ("2020", "2025"):
        product = composite_report["products"][year]["products"]
        for kind in ("four_band", "rgb", "valid_mask", "provenance", "observation_date"):
            validation["rasters"].append(
                raster_validation(ROOT / product[kind])
            )

        rgb_source = ROOT / product["rgb"]
        preview_path = (
            ROOT / "data" / "phase2" / "previews" / f"{year}-median-RGB.png"
        )
        validation["previews"].append(preview(rgb_source, preview_path))

        cog_path = (
            ROOT / "data" / "phase2" / "cog" / f"{year}-median-RGB-cog.tif"
        )
        cog_path.parent.mkdir(parents=True, exist_ok=True)
        cog_translate(
            rgb_source,
            cog_path,
            {
                "driver": "GTiff",
                "compress": "DEFLATE",
                "blockxsize": 512,
                "blockysize": 512,
            },
            indexes=[1, 2, 3],
            nodata=0,
            use_cog_driver=True,
            quiet=True,
        )
        is_valid, errors, warnings = cog_validate(str(cog_path), quiet=True)
        validation["cogs"].append(
            {
                "year": year,
                "source": str(rgb_source.relative_to(ROOT)).replace("\\", "/"),
                "cog": str(cog_path.relative_to(ROOT)).replace("\\", "/"),
                "bytes": cog_path.stat().st_size,
                "sha256": sha256(cog_path),
                "valid": is_valid,
                "errors": errors,
                "warnings": warnings,
            }
        )

    output = ROOT / "data" / "phase2" / "validation_2020_2025.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(validation, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "report": str(output.relative_to(ROOT)).replace("\\", "/"),
                "cogs_valid": sum(item["valid"] for item in validation["cogs"]),
                "raster_count": len(validation["rasters"]),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
