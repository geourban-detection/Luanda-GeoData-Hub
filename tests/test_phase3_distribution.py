from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[1]
PHASE3_SCENE_IDS = (
    "earth-search:S2A_T33LUL_20200719T092922_L2A",
    "planetary-computer:S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
)


def _phase3_catalog_products_available() -> bool:
    database = get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    if not database.is_file():
        return False
    uri = f"{database.resolve().as_uri()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        rows = connection.execute(
            "SELECT id, payload_json FROM scenes WHERE id IN (?, ?)",
            PHASE3_SCENE_IDS,
        ).fetchall()
    scenes = {scene_id: json.loads(payload) for scene_id, payload in rows}
    if set(scenes) != set(PHASE3_SCENE_IDS):
        return False
    return all(
        scene.get("readiness_status") == "ready_partial"
        and bool((scene.get("quality_metadata") or {}).get("validation_status"))
        and bool((scene.get("products") or {}).get("cogs"))
        and all(
            _local_product_exists(path)
            for path in (scene.get("products") or {}).get("cogs", {}).values()
        )
        for scene in scenes.values()
    )


def _local_product_exists(value: str) -> bool:
    path = Path(value)
    if path.is_file():
        return True
    if path.is_absolute():
        parts = path.parts
        data_index = next((index for index, part in enumerate(parts) if part == "data"), None)
        if data_index is not None:
            path = ROOT.joinpath(*parts[data_index:])
    else:
        path = ROOT / path
    return path.is_file()


PHASE3_PRODUCTS_AVAILABLE = _phase3_catalog_products_available()
PHASE3_DATA_MISSING = "Phase 3 processed COG products are not registered locally in this checkout"
SCENE_IDS = (
    "earth-search:S2A_T33LUL_20200719T092922_L2A",
    "planetary-computer:S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
)


@pytest.mark.skipif(not PHASE3_PRODUCTS_AVAILABLE, reason=PHASE3_DATA_MISSING)
def test_phase3_distribution_contract_exposes_partial_status() -> None:
    response = client.get("/api/v1/catalog/scenes")
    assert response.status_code == 200
    payload = response.json()
    scenes = {scene["scene_id"]: scene for scene in payload["scenes"]}
    for scene_id in SCENE_IDS:
        scene = scenes[scene_id]
        assert scene["readiness_status"] == "ready_partial"
        assert set(scene["available_bands"]) == {
            "B02", "B03", "B04", "B08", "B05", "B06", "B07", "B8A", "B11", "B12"
        }
        assert scene["missing_bands"] == []


@pytest.mark.skipif(not PHASE3_PRODUCTS_AVAILABLE, reason=PHASE3_DATA_MISSING)
def test_phase3_quality_and_assets_are_distributed() -> None:
    for scene_id in SCENE_IDS:
        quality = client.get(f"/api/v1/catalog/scenes/{scene_id}/quality")
        assert quality.status_code == 200
        expected_validation = (quality.json()["quality_metadata"] or {}).get(
            "validation_status", "pending"
        )
        assert quality.json()["validation_status"] == expected_validation
        assets = client.get(f"/api/v1/catalog/scenes/{scene_id}/assets")
        assert assets.status_code == 200
        assert assets.json()["assets"]


def test_hydrography_distribution_exposes_real_pilot_layer() -> None:
    listing = client.get("/api/v1/catalog/hydrography")
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    detail = client.get("/api/v1/catalog/hydrography/geourban-pilot-waterways")
    assert detail.status_code == 200
    assert detail.json()["feature_count"] > 0


def test_phase31_manifest_preserves_twelve_authorized_assets_without_execution() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest_path = root / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["asset_count"] == 12
    assert manifest["download_authorized"] is True
    assert manifest["safe_download_allowed"] is False
    assert manifest["download_started"] is False
    assert manifest["raster_downloads_performed"] is False
    assert len(manifest["assets"]) == 12
    assert all(item["authorization_status"] == "authorized" for item in manifest["assets"])
    assert all(
        item["band"] in {"B05", "B06", "B07", "B8A", "B11", "B12"}
        for item in manifest["assets"]
    )


def test_phase31_pre_acquisition_review_records_authorization_and_scientific_checks() -> None:
    root = Path(__file__).resolve().parents[1]
    report_path = root / "report" / "sentinel2" / "FASE3_1_PRE_ACQUISITION_REVIEW.md"
    manifest_path = root / "metadata" / "acquisition_plans" / "FASE3_1_PILOT_BANDS_MANIFEST.json"
    assert report_path.is_file()
    report = report_path.read_text(encoding="utf-8")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["asset_count"] == 12
    assert manifest["download_authorized"] is True
    assert "1.920.980" in report
    assert "2,1847999" in report
    assert "-8.747 N" in report
    assert "authorized" in report


def test_phase31_execution_records_twelve_verified_clipped_assets() -> None:
    root = Path(__file__).resolve().parents[1]
    execution_path = root / "metadata" / "acquisition_plans" / "FASE3_1_EXECUTION.json"
    execution = json.loads(execution_path.read_text(encoding="utf-8"))
    assert execution["status"] == "completed"
    assert execution["asset_count"] == execution["asset_count_completed"] == 12
    assert execution["completed_local_output_bytes"] == 32_446_300
    assert execution["sha256_recorded"] is True
    assert all(asset["sha256"] for asset in execution["assets"])
    assert all(asset["raster_profile"]["crs"] == "EPSG:32733" for asset in execution["assets"])
    assert all(
        asset["raster_profile"]["resolution"] == [20.0, 20.0]
        for asset in execution["assets"]
    )
    assert all(
        asset["band"] in {"B05", "B06", "B07", "B8A", "B11", "B12"}
        for asset in execution["assets"]
    )


def test_phase3_core_execution_records_base_bands_and_scl() -> None:
    root = Path(__file__).resolve().parents[1]
    execution_path = root / "metadata" / "acquisition_plans" / "FASE3_CORE_EXECUTION.json"
    execution = json.loads(execution_path.read_text(encoding="utf-8"))
    expected_bands = {"B02", "B03", "B04", "B08", "SCL"}
    assert execution["status"] == "completed"
    assert execution["scene_count"] == 2
    assert len(execution["assets"]) == 10
    assert {
        (asset["scene_id"], asset["band"]) for asset in execution["assets"]
    } == {
        (scene_id, band)
        for scene_id in PHASE3_SCENE_IDS
        for band in expected_bands
    }
    assert all(asset["sha256"] for asset in execution["assets"])
    assert all(asset["raster_profile"]["crs"] == "EPSG:32733" for asset in execution["assets"])
    assert all(
        asset["raster_profile"]["resolution"] == [20.0, 20.0]
        if asset["band"] == "SCL"
        else asset["raster_profile"]["resolution"] == [10.0, 10.0]
        for asset in execution["assets"]
    )


def test_phase3_processing_audit_records_all_validated_cogs() -> None:
    report_path = ROOT / "metadata/acquisition_plans/FASE3_CORE_PROCESSING.json"
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["status"] in {"completed", "partial"}
    assert report["scene_count"] == len(report["scenes"])
    assert report["scene_count"] + report.get("pending_scene_count", 0) == 7
    expected_cog_count = sum(
        len(scene["cogs"])
        + sum(bool(mask.get("cog")) for mask in scene["quality_masks"].values())
        for scene in report["scenes"]
    )
    assert report["cog_count"] == expected_cog_count
    for scene in report["scenes"]:
        assert scene["readiness_status"] == "ready_partial"
        assert set(scene["available_bands"]).isdisjoint(scene["missing_bands"])
        assert set(scene["available_bands"]) | set(scene["missing_bands"]) == {
            "B02", "B03", "B04", "B08", "B05", "B06", "B07", "B8A", "B11", "B12"
        }
        assert all(cog["valid"] and not cog["errors"] and not cog["warnings"]
                   for cog in scene["cogs"].values())
        assert all(mask["cog"]["valid"] for mask in scene["quality_masks"].values())
        assert all(not cog["path"].startswith("/") for cog in scene["cogs"].values())
