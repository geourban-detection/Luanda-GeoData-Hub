from unittest.mock import patch

import pytest
import requests
from fastapi.testclient import TestClient

from app.catalog.models import CompositeRequest
from app.catalog.repository import CatalogRepository
from app.main import app

client = TestClient(app)


def test_provider_refresh_preserves_locally_acquired_scene_metadata(tmp_path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    repository.upsert_scenes([{
        "id": "scene-1",
        "source": "earth-search",
        "acquired_at": "2020-07-19T00:00:00Z",
        "readiness_status": "acquired_partial",
        "local_available_bands": ["B05", "B06"],
        "quality_metadata": {"validation_status": "pending"},
        "products": {"original": {"B05": "/data/B05.tif"}},
    }])

    repository.upsert_scenes([{
        "id": "scene-1",
        "source": "earth-search",
        "acquired_at": "2020-07-19T00:00:00Z",
        "cloud_cover": 4.2,
        "readiness_status": None,
        "local_available_bands": None,
        "quality_metadata": None,
    }])

    scene = repository.get_scene("scene-1")
    assert scene is not None
    assert scene["cloud_cover"] == 4.2
    assert scene["readiness_status"] == "acquired_partial"
    assert scene["local_available_bands"] == ["B05", "B06"]
    assert scene["quality_metadata"] == {"validation_status": "pending"}
    assert scene["products"]["original"] == {"B05": "/data/B05.tif"}


def test_providers_endpoint_reports_optional_earth_engine() -> None:
    response = client.get("/api/providers")

    assert response.status_code == 200
    body = response.json()
    assert body["sources"][0]["id"] == "earth-search"
    assert body["earth_engine"]["enabled"] is False


def test_catalog_search_validates_date_range() -> None:
    response = client.get(
        "/api/catalog/search",
        params={"start": "2026-11-20", "end": "2026-11-01"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "bbox",
    (
        "13,-9,12,-8",
        "181,-9,182,-8",
        "13,-91,14,-90",
        "13,-9,nan,-8",
        "13,-9,14",
        "west,-9,14,-8",
    ),
)
def test_catalog_search_rejects_invalid_bbox(bbox: str) -> None:
    response = client.get(
        "/api/catalog/search",
        params={
            "start": "2026-11-01",
            "end": "2026-11-02",
            "bbox": bbox,
        },
    )

    assert response.status_code == 422


def test_catalog_search_hides_upstream_exception_details() -> None:
    with patch(
        "app.api.routes.catalog.search_sentinel2",
        side_effect=requests.ConnectionError("private upstream detail"),
    ):
        response = client.get(
            "/api/catalog/search",
            params={"start": "2026-11-01", "end": "2026-11-02"},
        )

    assert response.status_code == 502
    assert "private upstream detail" not in response.text


def test_composite_request_rejects_duplicate_scenes_and_reversed_dates() -> None:
    with pytest.raises(ValueError, match="scene_ids must not contain duplicates"):
        CompositeRequest(scene_ids=["scene-1", "scene-1"])
    with pytest.raises(ValueError, match="start must not be after end"):
        CompositeRequest(scene_ids=["scene-1"], start="2026-11-02", end="2026-11-01")


def test_catalog_search_uses_normalized_mock_scene() -> None:
    scenes = [
        {
            "id": "earth-search:S2A",
            "source": "earth-search",
            "source_name": "Element84 Earth Search",
            "collection": "sentinel-2-c1-l2a",
            "provider_item_id": "S2A",
            "acquired_at": "2026-08-22T00:00:00Z",
            "acquired_date": "2026-08-22",
            "cloud_cover": 12.5,
            "resolution_m": 10,
            "crs": "EPSG:32633",
            "bbox": [13.0, -9.0, 13.5, -8.5],
            "assets": {"B04": "https://example.test/B04.tif"},
            "license": "Copernicus",
            "renderable": True,
        }
    ]
    with patch("app.api.routes.catalog.search_sentinel2", return_value=scenes):
        response = client.get(
            "/api/catalog/search",
            params={"start": "2026-08-01", "end": "2026-08-31", "cloud_max": 40},
        )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["scenes"][0]["provider_item_id"] == "S2A"
