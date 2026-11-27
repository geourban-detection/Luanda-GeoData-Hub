from __future__ import annotations

import argparse
import csv
import hashlib
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
METADATA_DIR = ROOT / "metadata"
LOGS_DIR = ROOT / "logs"

SOURCES = {
    "geoboundaries-adm1": (
        "https://www.geoboundaries.org/data/snapshots/"
        "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
        "gbOpen/AGO/ADM1/geoBoundaries-AGO-ADM1.geojson"
    ),
    "geoboundaries-adm2": (
        "https://www.geoboundaries.org/data/snapshots/"
        "1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/"
        "gbOpen/AGO/ADM2/geoBoundaries-AGO-ADM2.geojson"
    ),
    "osm-angola-pbf": "https://download.geofabrik.de/africa/angola/angola-latest.osm.pbf",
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

    with requests.get(url, headers=headers, stream=True, timeout=60) as response:
        response.raise_for_status()
        mode = "ab" if start else "wb"
        with temp.open(mode) as stream:
            for block in response.iter_content(chunk_size=1024 * 1024):
                if block:
                    stream.write(block)

    temp.replace(destination)
    return True


def output_path(source_id: str) -> Path:
    url = SOURCES[source_id]
    name = Path(urlparse(url).path).name
    if source_id.startswith("geoboundaries"):
        category = ROOT / "data" / "raw" / "administrative" / "boundaries"
    else:
        category = ROOT / "data" / "raw" / "administrative" / "infrastructure"
        if source_id == "osm-angola-pbf":
            category = ROOT / "data" / "raw" / "buildings" / "osm"
    return category / name


def validate_zip(path: Path) -> bool:
    if not zipfile.is_zipfile(path):
        return False
    with zipfile.ZipFile(path) as archive:
        bad_member = archive.testzip()
        return bad_member is None


def record(source_id: str, path: Path, validation: str) -> dict:
    url = SOURCES[source_id]
    return {
        "id": source_id,
        "name": path.name,
        "category": "administrative" if source_id.startswith("geoboundaries") else "buildings",
        "institution": (
            "geoBoundaries"
            if source_id.startswith("geoboundaries")
            else "Geofabrik / OpenStreetMap"
        ),
        "source_url": url,
        "license": "Public Domain" if source_id.startswith("geoboundaries") else "ODbL",
        "format": path.suffix.lstrip(".").upper(),
        "resolution": "n/a",
        "crs": "original",
        "temporal_start": "",
        "temporal_end": "",
        "reference_date": datetime.now(UTC).date().isoformat(),
        "download_date": datetime.now(UTC).isoformat(),
        "size_bytes": path.stat().st_size if path.exists() else 0,
        "sha256": sha256(path) if path.exists() else "",
        "coverage": "Angola / Luanda",
        "local_path": str(path.relative_to(ROOT)).replace("\\", "/") if path.exists() else "",
        "validation_status": validation,
        "processing_status": "pending",
        "observations": "",
    }


def update_inventory(records: list[dict]) -> None:
    METADATA_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = METADATA_DIR / "datasets.csv"
    json_path = METADATA_DIR / "datasets.json"

    existing = {}
    if csv_path.exists():
        with csv_path.open("r", encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                existing[row["id"]] = row

    for record_item in records:
        existing[record_item["id"]] = record_item

    fieldnames = list(records[0].keys()) if records else [
        "id", "name", "category", "institution", "source_url", "license", "format",
        "resolution", "crs", "temporal_start", "temporal_end", "reference_date",
        "download_date", "size_bytes", "sha256", "coverage", "local_path",
        "validation_status", "processing_status", "observations",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(existing.values())

    json_path.write_text(
        json.dumps(list(existing.values()), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sources", nargs="+", choices=sorted(SOURCES), default=list(SOURCES))
    args = parser.parse_args()

    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    records = []
    for source_id in args.sources:
        path = output_path(source_id)
        print(f"Downloading {source_id}: {SOURCES[source_id]}")
        downloaded = download(SOURCES[source_id], path)
        status = "downloaded" if downloaded else "already-present"
        validation = "pending"
        if path.exists():
            if path.suffix.lower() == ".zip":
                validation = "valid" if validate_zip(path) else "invalid"
            else:
                validation = "present-integrity-sha256"
        size = path.stat().st_size if path.exists() else 0
        print(f"{status}; validation={validation}; size={size}")
        records.append(record(source_id, path, validation))

    update_inventory(records)


if __name__ == "__main__":
    main()
