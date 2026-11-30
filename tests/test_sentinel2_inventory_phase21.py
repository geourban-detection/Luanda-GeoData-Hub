import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
INVENTORY_MANIFEST = ROOT / "data" / "geourban" / "sentinel2_inventory_2020_2025.json"
pytestmark = pytest.mark.skipif(
    not INVENTORY_MANIFEST.is_file(),
    reason="Phase 2.1 Sentinel-2 inventory is not present in this checkout",
)


def test_phase21_inventory_manifest_exists_and_covers_six_years() -> None:
    manifest = INVENTORY_MANIFEST
    assert manifest.is_file()
    report = json.loads(manifest.read_text(encoding="utf-8"))

    assert report["aoi"]["epsg"] == 4326
    assert report["aoi"]["area_calculated_km2"] > 700
    assert set(report["years"]) == {
        "2020",
        "2021",
        "2022",
        "2023",
        "2024",
        "2025",
    }


def test_phase21_candidates_have_required_catalog_fields() -> None:
    manifest = INVENTORY_MANIFEST
    report = json.loads(manifest.read_text(encoding="utf-8"))

    for year_data in report["years"].values():
        assert "candidate_count" in year_data
        assert "eligible_count" in year_data
        assert "selected_for_validation" in year_data
        for candidate in year_data["candidates"][:10]:
            assert candidate["id"]
            assert candidate["provider"] in {
                "earth-search",
                "planetary-computer",
            }
            assert candidate["datetime"]
            assert candidate["geometry_coverage_fraction"] >= 0
            assert "assets_available" in candidate
