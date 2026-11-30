from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app

client = TestClient(app)
PHASE3_SCENE_IDS = (
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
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
        Path(path).is_file()
        for scene in scenes.values()
        for category in (scene.get("products") or {}).values()
        for path in (category or {}).values()
    )


PHASE3_PRODUCTS_AVAILABLE = _phase3_catalog_products_available()
PHASE3_DATA_MISSING = "Phase 3 scene products are not registered locally in this checkout"
SCENE_IDS = (
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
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
        assert scene["available_bands"] == ["B02", "B03", "B04", "B08"]
        assert set(scene["missing_bands"]) == {"B05", "B06", "B07", "B8A", "B11", "B12"}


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
