from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "administrative" / "boundaries"
PROCESSED = ROOT / "data" / "processed" / "administrative"
PROCESSED.mkdir(parents=True, exist_ok=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> None:
    adm1_path = RAW / "geoBoundaries-AGO-ADM1.geojson"
    adm2_path = RAW / "geoBoundaries-AGO-ADM2.geojson"

    adm1 = gpd.read_file(adm1_path)
    luanda = adm1.loc[adm1["shapeName"].eq("Luanda")].copy()
    if luanda.empty:
        raise RuntimeError("Luanda province was not found in ADM1 data")

    adm2 = gpd.read_file(adm2_path)
    adm2_projected = adm2.to_crs("EPSG:32733")
    luanda_projected = luanda.to_crs("EPSG:32733")
    adm2_luanda = adm2.loc[
        adm2_projected.centroid.within(luanda_projected.geometry.union_all())
    ].copy()

    province_out = PROCESSED / "luanda-province-adm1-2021.geojson"
    municipal_out = PROCESSED / "luanda-municipalities-adm2-2006.geojson"
    luanda.to_file(province_out, driver="GeoJSON")
    adm2_luanda.to_file(municipal_out, driver="GeoJSON")

    for path in (province_out, municipal_out):
        print(f"{path.relative_to(ROOT)}\t{path.stat().st_size}\t{sha256(path)}")

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "province_source": {
            "path": str(adm1_path.relative_to(ROOT)).replace("\\", "/"),
            "reference_year": 2021,
            "source": "geoBoundaries / U.S. Census Bureau",
            "status": "validated-open-data",
            "limitation": "Not an official source for the 2024 Angolan legal division.",
        },
        "municipality_source": {
            "path": str(adm2_path.relative_to(ROOT)).replace("\\", "/"),
            "reference_year": 2006,
            "source": "geoBoundaries / Wikimedia Commons",
            "status": "validated-open-data",
            "limitation": "Historical 2006 division; do not interpret as current 2024 boundaries.",
        },
        "municipalities": adm2_luanda["shapeName"].tolist(),
    }
    (PROCESSED / "luanda-boundaries-validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
