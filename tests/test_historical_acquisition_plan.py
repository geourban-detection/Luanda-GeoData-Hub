from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PLAN_PATH = ROOT / "metadata" / "acquisition_plans" / "GEODATA_SENTINEL2_HISTORICAL_SERIES_2020_2025.json"
PILOT_PATH = ROOT / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
REPORT_PATH = (
    ROOT / "report" / "sentinel2" / "FASE3_1_HISTORICAL_SERIES_ACQUISITION_PLAN.md"
)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_historical_plan_has_six_annual_observations_and_separate_pilot() -> None:
    plan = load_json(PLAN_PATH)
    annual = [obs for obs in plan["observations"] if obs["role"] == "annual"]
    pilot = [obs for obs in plan["observations"] if obs["role"] == "additional_pilot"]
    assert len(annual) == 6
    assert [(obs["date"], obs["processing_baseline"]) for obs in annual] == [
        ("2020-07-19", "05.00"),
        ("2021-05-25", "05.00"),
        ("2022-06-04", "05.10"),
        ("2023-09-07", "05.10"),
        ("2024-08-02", "05.11"),
        ("2025-09-01", "05.11"),
    ]
    assert len(pilot) == 1
    assert pilot[0]["date"] == "2022-06-09"
    assert pilot[0]["stac_item_id"] == (
        "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636"
    )


def test_canonical_local_assets_are_not_proposed_again() -> None:
    plan = load_json(PLAN_PATH)
    for observation in plan["observations"]:
        local_bands = {
            asset["band"]
            for asset in observation["local_assets"]
            if asset["category"] == "spectral_band"
        }
        pending_bands = {
            asset["band"]
            for asset in observation["pending_assets"]
            if asset["category"] == "spectral_band"
        }
        assert not local_bands & pending_bands
        assert all(
            asset["validation_status"] != "hash_mismatch"
            for asset in observation["local_assets"]
        )


def test_legacy_baselines_are_documented_but_not_reused() -> None:
    plan = load_json(PLAN_PATH)
    for observation in plan["observations"]:
        for asset in observation["local_assets"]:
            assert asset["processing_baseline"] == observation["processing_baseline"]
    annual_2021 = next(
        obs for obs in plan["observations"] if obs["date"] == "2021-05-25"
    )
    annual_2022 = next(
        obs for obs in plan["observations"] if obs["date"] == "2022-06-04"
    )
    assert any(
        product["processing_baseline"] == "03.00"
        for product in annual_2021["legacy_products_excluded"]
    )
    assert any(
        product["processing_baseline"] == "04.00"
        for product in annual_2022["legacy_products_excluded"]
    )
    annual_2021_b02 = next(
        asset for asset in annual_2021["local_assets"] if asset["band"] == "B02"
    )
    assert annual_2021_b02["validation_status"] == "hash_and_size_match_stac"
    assert annual_2021_b02["size_matches_stac"] is True
    assert annual_2021_b02["hash_matches_metadata"] is True


def test_prior_twelve_authorizations_are_preserved_once() -> None:
    plan = load_json(PLAN_PATH)
    pilot_manifest = load_json(PILOT_PATH)
    assert pilot_manifest["asset_count"] == 12
    assert pilot_manifest["download_authorized"] is True
    assert pilot_manifest["safe_download_allowed"] is False
    assert not any(
        "until each authorization_status is changed" in restriction
        for restriction in pilot_manifest["restrictions"]
    )
    assert all(
        asset["authorization_status"] == "authorized"
        for asset in pilot_manifest["assets"]
    )
    plan_authorized = [
        asset
        for obs in plan["observations"]
        for asset in obs["authorized_assets"]
    ]
    assert len(plan_authorized) == 12
    assert {asset["band"] for asset in plan_authorized} == {
        "B05",
        "B06",
        "B07",
        "B8A",
        "B11",
        "B12",
    }


def test_no_duplicate_remote_assets_across_lots() -> None:
    plan = load_json(PLAN_PATH)
    refs = [
        (asset["stac_item_id"], asset["band"])
        for obs in plan["observations"]
        for key in ("authorized_assets", "pending_assets")
        for asset in obs[key]
    ]
    assert len(refs) == len(set(refs))


def test_2023_canonical_baseline_is_not_replaced_by_pb0509() -> None:
    plan = load_json(PLAN_PATH)
    observation = next(
        obs for obs in plan["observations"] if obs["date"] == "2023-09-07"
    )
    assert observation["processing_baseline"] == "05.10"
    assert observation["stac_item_id"] == (
        "S2B_MSIL2A_20230907T090559_R050_T33LUL_20240916T152818"
    )
    assert any(
        product.get("processing_baseline") == "05.09"
        for product in observation["legacy_products_excluded"]
    )
    assert all(
        asset["processing_baseline"] == "05.10"
        for asset in observation["local_assets"]
    )


def test_plan_does_not_mislabel_http_409_as_public_access() -> None:
    plan = load_json(PLAN_PATH)
    for observation in plan["observations"]:
        for key in ("authorized_assets", "pending_assets"):
            for asset in observation[key]:
                if asset["head_status"] == 409:
                    assert asset["access_status"] == "blocked_http_409"
                if asset["anonymous_head_status"] == 409:
                    assert asset["access_status"] != "available_direct"
                    if asset["access_status"] == "available_via_signing":
                        assert asset["head_status"] == 200
                assert asset["range_result"] != "not_tested_xml"


def test_new_assets_remain_pending_and_downloads_are_not_started() -> None:
    plan = load_json(PLAN_PATH)
    pending = [
        asset
        for obs in plan["observations"]
        for asset in obs["pending_assets"]
    ]
    assert pending
    assert all(asset["authorization_status"] == "pending_approval" for asset in pending)
    assert all(asset["download_status"] == "not_started" for asset in pending)
    assert plan["download_started"] is False
    assert plan["raster_downloads_performed"] is False
    assert plan["download_authorized"] is False


def test_spectral_auxiliary_and_xml_totals_are_separate_and_reconciled() -> None:
    plan = load_json(PLAN_PATH)
    pending = [
        asset
        for obs in plan["observations"]
        for asset in obs["pending_assets"]
    ]
    totals = plan["totals"]
    assert totals["new_pending_spectral_bands"] == sum(
        asset["category"] == "spectral_band" for asset in pending
    )
    assert totals["new_pending_auxiliary_assets"] == sum(
        asset["category"] == "auxiliary" for asset in pending
    )
    assert totals["new_pending_xml_files"] == sum(
        asset["category"] == "metadata_xml" for asset in pending
    )
    assert totals["new_pending_assets"] == len(pending)


def test_report_has_seven_observations_and_lot_decision_table() -> None:
    report = REPORT_PATH.read_text(encoding="utf-8")
    assert report.count("| Anual |") == 6
    assert report.count("| Piloto adicional |") == 1
    assert "Totais por lote para decisão manual" in report
    assert "Não foi iniciado qualquer download" in report
