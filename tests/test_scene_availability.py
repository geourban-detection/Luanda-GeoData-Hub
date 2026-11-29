from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from fastapi.testclient import TestClient
from rasterio.transform import from_origin

import app.api.routes.imagery as imagery
from app.catalog.repository import CatalogRepository
from app.catalog.scene_availability import validate_scene_for_display
from app.main import app

client = TestClient(app)
BANDS = ("B02", "B03", "B04", "B08", "SCL")


def write_raster(
    path: Path,
    *,
    count: int = 1,
    resolution: int = 10,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=4,
        count=count,
        dtype="uint16",
        crs="EPSG:32733",
        transform=from_origin(300000, 9000000, resolution, resolution),
    ) as dataset:
        dataset.write(np.ones((count, 4, 4), dtype=np.uint16))


def direct_scene(tmp_path: Path, scene_id: str = "direct") -> dict:
    assets = {}
    for band in BANDS:
        path = tmp_path / f"{scene_id}-{band}.tif"
        write_raster(path, resolution=20 if band == "SCL" else 10)
        assets[band] = str(path)
    return {
        "id": scene_id,
        "source": "earth-search",
        "provider_item_id": scene_id,
        "assets": assets,
        "products": {"original": assets},
    }


def test_validates_local_individual_band_products(tmp_path: Path) -> None:
    assets, error = validate_scene_for_display(direct_scene(tmp_path))

    assert error is None
    assert assets is not None
    assert set(assets) == set(BANDS)


def test_validates_stacked_spectral_product_and_scl(tmp_path: Path) -> None:
    spectral = tmp_path / "spectral.tif"
    scl = tmp_path / "SCL.tif"
    write_raster(spectral, count=4)
    write_raster(scl, resolution=20)
    scene = {
        "id": "stacked",
        "products": {"clipped": {"spectral": str(spectral), "SCL": str(scl)}},
    }

    assets, error = validate_scene_for_display(scene)

    assert error is None
    assert assets is not None
    assert [assets[band]["index"] for band in BANDS[:-1]] == [1, 2, 3, 4]
    assert assets["SCL"]["index"] == 1


def test_prefers_native_scl_and_uses_calibrated_reflectance_cogs(tmp_path: Path) -> None:
    scene = direct_scene(tmp_path, "calibrated")
    reflectance = {}
    for band in BANDS[:-1]:
        path = tmp_path / f"{band}_reflectance.tif"
        write_raster(path)
        reflectance[band] = str(path)

    resampled_scl = tmp_path / "cog-SCL.tif"
    write_raster(resampled_scl, resolution=10)
    scene["products"] = {
        "original": scene["products"]["original"],
        "cogs": {**reflectance, "SCL": str(resampled_scl)},
    }

    assets, error = validate_scene_for_display(scene)

    assert error is None
    assert assets is not None
    assert assets["SCL"]["path"] == scene["products"]["original"]["SCL"]
    assert assets["B04"]["path"] == reflectance["B04"]
    assert assets["B04"]["reflectance_calibrated"] is True


def test_rejects_missing_or_wrong_resolution_band(tmp_path: Path) -> None:
    scene = direct_scene(tmp_path)
    scene["products"]["original"].pop("SCL")

    assets, error = validate_scene_for_display(scene)

    assert assets is None
    assert error is not None
    assert "SCL" in error


def test_available_scenes_endpoint_filters_unvalidated_catalog_rows(
    tmp_path: Path,
    monkeypatch,
) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    valid = direct_scene(tmp_path, "valid")
    invalid = {
        "id": "incomplete",
        "source": "earth-search",
        "provider_item_id": "incomplete",
        "assets": {"B02": "https://example.test/B02.tif"},
    }
    repository.upsert_scenes([valid, invalid])
    monkeypatch.setattr(imagery, "repository", repository)

    response = client.get("/api/imagery/scenes/available")

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["unavailable_count"] == 1
    assert [scene["id"] for scene in payload["scenes"]] == ["valid"]
    assert set(payload["scenes"][0]["available_bands"]) == set(BANDS)
