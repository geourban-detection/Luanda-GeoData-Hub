from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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
