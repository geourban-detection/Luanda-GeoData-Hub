from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import planetary_computer
import rasterio
import requests

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "dem-s09-e013": "https://elevationeuwest.blob.core.windows.net/copernicus-dem/COP30_hh/Copernicus_DSM_COG_10_S09_00_E013_00_DEM.tif",
    "dem-s10-e012": "https://elevationeuwest.blob.core.windows.net/copernicus-dem/COP30_hh/Copernicus_DSM_COG_10_S10_00_E012_00_DEM.tif",
    "worldcover-2021-s09e012": "https://ai4edataeuwest.blob.core.windows.net/esa-worldcover/v200/2021/map/ESA_WorldCover_10m_2021_v200_S09E012_Map.tif",
    "worldcover-2021-s12e012": "https://ai4edataeuwest.blob.core.windows.net/esa-worldcover/v200/2021/map/ESA_WorldCover_10m_2021_v200_S12E012_Map.tif",
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, destination: Path) -> bool:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = destination.with_suffix(destination.suffix + ".part")
    if destination.exists():
        return False

    headers = {}
    start = temp.stat().st_size if temp.exists() else 0
    if start:
        headers["Range"] = f"bytes={start}-"
    signed_url = (
        planetary_computer.sign_url(url)
        if "elevation" in url or "ai4edata" in url
        else url
    )
    with requests.get(signed_url, headers=headers, stream=True, timeout=120) as response:
        response.raise_for_status()
        with temp.open("ab" if start else "wb") as stream:
            for block in response.iter_content(1024 * 1024):
                if block:
                    stream.write(block)
    temp.replace(destination)
    return True


def validate_raster(path: Path) -> dict:
    with rasterio.open(path) as dataset:
        return {
            "width": dataset.width,
            "height": dataset.height,
            "crs": str(dataset.crs),
            "bounds": list(dataset.bounds),
            "count": dataset.count,
            "dtype": dataset.dtypes[0],
        }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", nargs="+", choices=sorted(SOURCES), default=list(SOURCES))
    args = parser.parse_args()

    records = []
    for source_id in args.sources:
        url = SOURCES[source_id]
        name = Path(urlparse(url).path).name
        category = "terrain/copernicus-dem" if source_id.startswith("dem") else "buildings"
        if source_id.startswith("worldcover"):
            category = "satellite"
        destination = ROOT / "data" / "raw" / category / name

        downloaded = download(url, destination)
        validation = validate_raster(destination)
        record = {
            "id": source_id,
            "name": name,
            "category": "terrain" if source_id.startswith("dem") else "satellite",
            "institution": "European Union / Copernicus",
            "source_url": url,
            "license": "European Commission Reuse Notice",
            "format": "GeoTIFF",
            "resolution": "30 m" if source_id.startswith("dem") else "10 m",
            "crs": validation["crs"],
            "temporal_start": "",
            "temporal_end": "2021" if source_id.startswith("worldcover") else "",
            "reference_date": "2021" if source_id.startswith("worldcover") else "2021",
            "download_date": datetime.now(UTC).isoformat(),
            "size_bytes": destination.stat().st_size,
            "sha256": sha256(destination),
            "coverage": json.dumps(validation["bounds"]),
            "local_path": str(destination.relative_to(ROOT)).replace("\\", "/"),
            "validation_status": "valid-raster",
            "processing_status": "pending",
            "observations": "Downloaded tile intersects AOI and requires clipping.",
        }
        records.append(record)
        print(
            json.dumps(
                {"source": source_id, "downloaded": downloaded, **record},
                ensure_ascii=False,
            )
        )

    inventory_path = ROOT / "metadata" / "raster_downloads.json"
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    inventory_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
