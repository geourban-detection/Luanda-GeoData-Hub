from __future__ import annotations

import json
from pathlib import Path

import rasterio
from rio_cogeo.cogeo import cog_translate, cog_validate

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"


def sha256(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    results = []
    for scene in report["scenes"]:
        directory = ROOT / scene["directory"]
        raw = directory / "raw"
        cog_dir = directory / "cog"
        cog_dir.mkdir(parents=True, exist_ok=True)
        for band in ("B02", "B03", "B04", "B08", "SCL"):
            source = raw / f"{band}.tif"
            if not source.is_file():
                continue
            destination = cog_dir / f"{band}.tif"
            cog_translate(
                source,
                destination,
                {
                    "driver": "GTiff",
                    "compress": "DEFLATE",
                    "blockxsize": 512,
                    "blockysize": 512,
                },
                indexes=[1],
                nodata=0,
                use_cog_driver=True,
                quiet=True,
            )
            valid, errors, warnings = cog_validate(
                str(destination),
                quiet=True,
            )
            with rasterio.open(destination) as dataset:
                dimensions = [dataset.width, dataset.height]
                crs = str(dataset.crs)
                resolution = [
                    abs(dataset.transform.a),
                    abs(dataset.transform.e),
                ]
            results.append(
                {
                    "scene_id": scene["scene_id"],
                    "band": band,
                    "path": str(destination.relative_to(ROOT)).replace(
                        "\\",
                        "/",
                    ),
                    "bytes": destination.stat().st_size,
                    "sha256": sha256(destination),
                    "valid": valid,
                    "errors": errors,
                    "warnings": warnings,
                    "dimensions": dimensions,
                    "crs": crs,
                    "resolution": resolution,
                }
            )
    output = ROOT / "data" / "geourban" / "pilot_cog_validation.json"
    output.write_text(
        json.dumps(
            {"cogs": results, "all_valid": all(item["valid"] for item in results)},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "count": len(results),
                "all_valid": all(item["valid"] for item in results),
                "report": str(output.relative_to(ROOT)).replace("\\", "/"),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
