import json
from pathlib import Path

import pytest
import rasterio

ROOT = Path(__file__).resolve().parents[1]
PHASE2_ARTIFACTS = (
    ROOT / "data" / "phase2" / "composites_2020_2025.json",
    ROOT / "data" / "phase2" / "prepared" / "2020" / "2020-provenance.tif",
    ROOT / "data" / "phase2" / "prepared" / "2020" / "2020-observation-date.tif",
    ROOT / "data" / "phase2" / "prepared" / "2025" / "2025-provenance.tif",
    ROOT / "data" / "phase2" / "prepared" / "2025" / "2025-observation-date.tif",
    ROOT / "data" / "phase2" / "validation_2020_2025.json",
)
PHASE2_DATA_AVAILABLE = all(path.is_file() for path in PHASE2_ARTIFACTS)
pytestmark = pytest.mark.skipif(
    not PHASE2_DATA_AVAILABLE,
    reason="Phase 2 composite artifacts are not present in this checkout",
)


def test_phase2_annual_composites_are_spatially_compatible() -> None:
    report = json.loads(
        (ROOT / "data" / "phase2" / "composites_2020_2025.json").read_text(
            encoding="utf-8"
        )
    )
    comparability = report["comparability"]

    assert comparability["same_crs"]
    assert comparability["same_dimensions"]
    assert comparability["same_resolution"]
    assert comparability["same_bounds"]
    assert comparability["common_valid_fraction"] > 0
    assert comparability["common_valid_area_km2"] > 0


def test_phase2_provenance_and_dates_are_valid() -> None:
    for year in ("2020", "2025"):
        prepared = ROOT / "data" / "phase2" / "prepared" / year
        provenance = prepared / f"{year}-provenance.tif"
        date = prepared / f"{year}-observation-date.tif"
        assert provenance.is_file()
        assert date.is_file()

        with rasterio.open(provenance) as provenance_dataset:
            provenance_values = provenance_dataset.read(1)
            assert provenance_dataset.dtypes[0] == "uint16"

        with rasterio.open(date) as date_dataset:
            date_values = date_dataset.read(1)
            assert date_dataset.dtypes[0] == "uint32"
            assert date_values.min() >= 0

        assert provenance_values.shape == date_values.shape


def test_phase2_cogs_pass_validation() -> None:
    validation = json.loads(
        (ROOT / "data" / "phase2" / "validation_2020_2025.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(validation["cogs"]) == 2
    assert all(item["valid"] for item in validation["cogs"])
