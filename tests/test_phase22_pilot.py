import hashlib
import json
from pathlib import Path

import pytest
import rasterio
from fastapi.testclient import TestClient

from app.main import app

ROOT = Path(__file__).resolve().parents[1]
client = TestClient(app)

SCENE_IDS = (
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
)
NEWLY_AUTHORIZED_SCENE_IDS = (
    "earth-search:S2A_T33LUL_20210525T092806_L2A",
    "earth-search:S2B_T33LUL_20230907T093116_L2A",
    "earth-search:S2B_T33LUL_20240802T092157_L2A",
)
PILOT_PRODUCT_REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"


def _pilot_products_available() -> bool:
    validation_path = ROOT / "data" / "geourban" / "pilot_cog_validation.json"
    if not PILOT_PRODUCT_REPORT.is_file() or not validation_path.is_file():
        return False
    report = json.loads(PILOT_PRODUCT_REPORT.read_text(encoding="utf-8"))
    validation = json.loads(validation_path.read_text(encoding="utf-8"))
    local_assets = [
        Path(record["path"])
        for scene in report["scenes"]
        for record in scene["band_records"].values()
    ]
    cog_assets = [ROOT / item["path"] for item in validation["cogs"]]
    return all(path.is_file() for path in local_assets + cog_assets)


PILOT_PRODUCTS_AVAILABLE = _pilot_products_available()
PILOT_DATA_MISSING = "Downloaded Phase 2.2 pilot products are not present in this checkout"


@pytest.mark.skipif(not PILOT_PRODUCTS_AVAILABLE, reason=PILOT_DATA_MISSING)
def test_authorized_pilot_products_exist() -> None:
    report = json.loads(
        (
            ROOT
            / "data"
            / "geourban"
            / "pilot_acquisition_2020_2022.json"
        ).read_text(encoding="utf-8")
    )
    assert [scene["scene_id"] for scene in report["scenes"]] == list(SCENE_IDS)
    assert all(scene["status"] == "completed" for scene in report["scenes"])

    for scene in report["scenes"]:
        for band, record in scene["band_records"].items():
            path = Path(record["path"])
            assert path.is_file()
            actual = hashlib.sha256(path.read_bytes()).hexdigest()
            assert actual == record["sha256"]


@pytest.mark.skipif(not PILOT_PRODUCTS_AVAILABLE, reason=PILOT_DATA_MISSING)
def test_pilot_spectral_and_scl_resolutions() -> None:
    report = json.loads(
        (
            ROOT
            / "data"
            / "geourban"
            / "pilot_acquisition_2020_2022.json"
        ).read_text(encoding="utf-8")
    )
    for scene in report["scenes"]:
        directory = ROOT / scene["directory"]
        for band in ("B02", "B03", "B04", "B08"):
            path = directory / "raw" / f"{band}.tif"
            assert path.is_file()
            with rasterio.open(path) as dataset:
                assert str(dataset.crs) == "EPSG:32733"
                assert abs(dataset.transform.a) == 10
                assert abs(dataset.transform.e) == 10
        with rasterio.open(directory / "raw" / "SCL.tif") as scl:
            assert abs(scl.transform.a) == 20
            assert abs(scl.transform.e) == 20


@pytest.mark.skipif(not PILOT_PRODUCTS_AVAILABLE, reason=PILOT_DATA_MISSING)
def test_pilot_cogs_are_validated() -> None:
    report = json.loads(
        (
            ROOT
            / "data"
            / "geourban"
            / "pilot_cog_validation.json"
        ).read_text(encoding="utf-8")
    )
    assert report["all_valid"]
    assert len(report["cogs"]) == 10
    assert all(item["valid"] for item in report["cogs"])


@pytest.mark.skipif(not PILOT_PRODUCTS_AVAILABLE, reason=PILOT_DATA_MISSING)
def test_pilot_api_exposes_scenes_assets_metadata_and_preview() -> None:
    for scene_id in SCENE_IDS:
        scene_response = client.get(f"/api/imagery/scenes/{scene_id}")
        assert scene_response.status_code == 200

        assets_response = client.get(
            f"/api/imagery/scenes/{scene_id}/assets"
        )
        assert assets_response.status_code == 200
        assert len(assets_response.json()["assets"]) >= 5

        metadata_response = client.get(
            f"/api/imagery/scenes/{scene_id}/metadata"
        )
        assert metadata_response.status_code == 200

        preview_response = client.get(
            f"/api/imagery/scenes/{scene_id}/preview"
        )
        assert preview_response.status_code == 200


@pytest.mark.skipif(not PILOT_PRODUCTS_AVAILABLE, reason=PILOT_DATA_MISSING)
def test_acquisition_preview_and_download_reuse_local_assets() -> None:
    for scene_id in SCENE_IDS:
        preview = client.post(
            "/api/acquisitions/preview",
            json={"scene_id": scene_id},
        )
        assert preview.status_code == 200
        assert preview.json()["download_required"] is False

        download = client.post(
            "/api/acquisitions/download",
            json={"scene_id": scene_id},
        )
        assert download.status_code == 200
        assert download.json()["status"] == "completed"
        scene = client.get(f"/api/imagery/scenes/{scene_id}").json()
        assert len(scene["products"]["original"]) >= 5
        assert scene["products"]["clipped"] == {}


def test_acquisition_rejects_unapproved_scene() -> None:
    response = client.post(
        "/api/acquisitions/download",
        json={"scene_id": "S2A_UNAUTHORIZED_TEST_SCENE"},
    )
    assert response.status_code == 403


def test_newly_authorized_scenes_can_be_previewed() -> None:
    for scene_id in NEWLY_AUTHORIZED_SCENE_IDS:
        response = client.post(
            "/api/acquisitions/preview",
            json={"scene_id": scene_id},
        )
        assert response.status_code == 200
