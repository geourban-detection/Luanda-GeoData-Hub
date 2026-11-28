from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[1]


def strip_signed_urls(value):
    if isinstance(value, dict):
        return {
            key: strip_signed_urls(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [strip_signed_urls(item) for item in value]
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        parts = urlsplit(value)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    return value


def main() -> None:
    pilot_report = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"
    if pilot_report.is_file():
        report = json.loads(pilot_report.read_text(encoding="utf-8"))
        pilot_report.write_text(
            json.dumps(
                strip_signed_urls(report),
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    for metadata in (
        ROOT
        / "data"
        / "geourban"
        / "imagery"
        / "sentinel2"
    ).rglob("metadata.json"):
        document = json.loads(metadata.read_text(encoding="utf-8"))
        metadata.write_text(
            json.dumps(
                strip_signed_urls(document),
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    for acquisition in (
        ROOT
        / "data"
        / "geourban"
        / "imagery"
        / "sentinel2"
    ).rglob("acquisition.json"):
        document = json.loads(acquisition.read_text(encoding="utf-8"))
        acquisition.write_text(
            json.dumps(
                strip_signed_urls(document),
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
    for raw in (
        ROOT
        / "data"
        / "geourban"
        / "imagery"
        / "sentinel2"
    ).rglob("raw/*.tif"):
        import rasterio

        with rasterio.open(raw, "r+") as dataset:
            source_href = dataset.tags().get("source_href")
            if source_href:
                parts = urlsplit(source_href)
                unsig = urlunsplit(
                    (parts.scheme, parts.netloc, parts.path, "", "")
                )
                dataset.update_tags(source_href=unsig)


if __name__ == "__main__":
    main()
