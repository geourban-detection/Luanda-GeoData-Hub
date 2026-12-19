from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd
import rasterio
from rasterio.io import MemoryFile
from rasterio.mask import mask
from rasterio.merge import merge

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data" / "processed" / "administrative" / "angola-provinces-adm1-2021.geojson"
RAW_TERRAIN = ROOT / "data" / "raw" / "terrain" / "copernicus-dem"
RAW_SATELLITE = ROOT / "data" / "raw" / "satellite"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def clip_and_save(paths: list[Path], output: Path, aoi) -> dict:
    output.parent.mkdir(parents=True, exist_ok=True)
    datasets = [rasterio.open(path) for path in paths]
    if len(datasets) == 1:
        with datasets[0] as dataset:
            clipped, transform = mask(dataset, aoi, crop=True)
            profile = dataset.profile.copy()
    else:
        mosaic, transform = merge(datasets)
        profile = datasets[0].profile.copy()
        for dataset in datasets:
            dataset.close()
        profile.update(
            driver="GTiff",
            height=mosaic.shape[1],
            width=mosaic.shape[2],
            transform=transform,
        )
        with MemoryFile() as memory:
            with memory.open(**profile) as temp:
                temp.write(mosaic)
            with memory.open() as temp:
                clipped, transform = mask(temp, aoi, crop=True)
                profile = temp.profile.copy()

    profile.update(
        driver="GTiff",
        height=clipped.shape[1],
        width=clipped.shape[2],
        transform=transform,
        compress="deflate",
    )
    with rasterio.open(output, "w", **profile) as destination:
        destination.write(clipped)
    return {
        "path": str(output.relative_to(ROOT)).replace("\\", "/"),
        "size_bytes": output.stat().st_size,
        "sha256": sha256(output),
        "width": clipped.shape[2],
        "height": clipped.shape[1],
        "crs": str(profile["crs"]),
    }


def main() -> None:
    aoi_frame = gpd.read_file(AOI_PATH).to_crs("EPSG:4326")
    aoi = [feature.__geo_interface__ for feature in aoi_frame.geometry]

    dem_paths = sorted(RAW_TERRAIN.glob("Copernicus_DSM_COG_*.tif"))
    worldcover_paths = sorted(RAW_SATELLITE.glob("ESA_WorldCover_10m_2021_*.tif"))

    dem_output = (
        ROOT
        / "data"
        / "processed"
        / "terrain"
        / "copernicus-dem"
        / "angola-copernicus-dem-glo30.tif"
    )
    worldcover_output = ROOT / "data" / "processed" / "satellite" / "esa-worldcover-2021.tif"

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "dem": clip_and_save(dem_paths, dem_output, aoi),
        "worldcover": clip_and_save(worldcover_paths, worldcover_output, aoi),
    }
    report_path = ROOT / "docs" / "raster_processing.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
