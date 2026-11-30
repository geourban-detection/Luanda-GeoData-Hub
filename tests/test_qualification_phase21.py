import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PHASE21_ARTIFACTS = (
    ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json",
    ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.csv",
    ROOT / "data" / "geourban" / "QUALIFICACAO_CENAS_2020_2025.md",
    ROOT / "data" / "geourban" / "download_estimate_2020_2025.json",
)
pytestmark = pytest.mark.skipif(
    not all(path.is_file() for path in PHASE21_ARTIFACTS),
    reason="Phase 2.1 qualification artifacts are not present in this checkout",
)


def test_qualification_outputs_are_complete() -> None:
    manifest = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json"
    csv_path = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.csv"
    report = ROOT / "data" / "geourban" / "QUALIFICACAO_CENAS_2020_2025.md"

    assert manifest.is_file()
    assert csv_path.is_file()
    assert report.is_file()

    data = json.loads(manifest.read_text(encoding="utf-8"))
    assert data["audit"]["catalog_entries"] == 195
    assert data["audit"]["unique_entries"] == 195
    assert data["audit"]["acquisitions_started"] is False
    assert len(data["scenes"]) == 195
    assert all(
        (scene["local_quality"] or {}).get("status") == "measured"
        for scene in data["scenes"]
    )

    with csv_path.open("r", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 195


def test_download_estimate_is_not_zero() -> None:
    estimate = json.loads(
        (
            ROOT
            / "data"
            / "geourban"
            / "download_estimate_2020_2025.json"
        ).read_text(encoding="utf-8")
    )

    assert estimate["scene_count"] == 21
    assert estimate["estimated_gib"] > 0


def test_phase211_reconciliation_totals_195() -> None:
    manifest = ROOT / "data" / "geourban" / "qualified_sentinel2_2020_2025.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    reconciliation = data["audit"]["reconciliation"]

    assert reconciliation["catalog_entries_original"] == 195
    assert reconciliation["unique_entries"] == 195
    assert reconciliation["duplicates_removed"] == 0
    assert reconciliation["sum_final_states"] == 195
    assert reconciliation["reconciled"]
    assert reconciliation["final_counts"]["selected"] == 21
    assert reconciliation["final_counts"]["reserve"] == 18
    assert reconciliation["final_counts"]["rejected"] == 156
    assert reconciliation["final_counts"].get("duplicate", 0) == 0
    assert reconciliation["final_counts"].get("unverified", 0) == 0
