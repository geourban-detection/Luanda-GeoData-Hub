from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.api.routes import distribution
from app.main import app


class FakeRepository:
    def __init__(self, scene: dict):
        self.scene = scene

    def list_scenes(self, limit: int = 100) -> list[dict]:
        return [self.scene]

    def get_scene(self, scene_id: str) -> dict | None:
        return self.scene if self.scene["id"] == scene_id else None

    def upsert_scenes(self, scenes: list[dict]) -> None:
        self.scene = scenes[0]


def test_existing_products_resolves_repository_relative_paths_in_docker(
    tmp_path: Path, monkeypatch
) -> None:
    asset = tmp_path / "data" / "raw" / "B05.tif"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"test raster")
    monkeypatch.setattr(distribution, "ROOT", tmp_path)

    products = distribution._existing_products({
        "products": {"original": {"B05": "data/raw/B05.tif"}}
    })

    assert products["original"]["B05"] == asset


def test_distribution_contract_only_exposes_http_asset_links(tmp_path: Path, monkeypatch) -> None:
    asset_path = tmp_path / "data" / "processed" / "band.tif"
    asset_path.parent.mkdir(parents=True)
    asset_path.write_bytes(b"raster")
    monkeypatch.setattr(distribution, "ROOT", tmp_path)
    scene = {
        "id": "scene-1",
        "source": "provider",
        "provider_item_id": "item-1",
        "acquired_at": "2022-06-09T09:06:01Z",
        "products": {"cogs": {"B04": str(asset_path)}},
        "quality_metadata": {"checked": True},
    }
    monkeypatch.setattr(distribution, "repository", FakeRepository(scene))
    client = TestClient(app)

    response = client.get("/api/v1/catalog/scenes")

    assert response.status_code == 200
    product = response.json()["scenes"][0]
    assert product["product_type"] == "source_scene"
    assert product["validation_status"] == "pending"
    assert product["assets"]["cogs"]["B04"] == {
        "href": "/api/v1/catalog/scenes/scene-1/assets/cogs/B04",
        "bytes": 6,
    }
    assert str(asset_path) not in response.text


def test_distribution_rejects_existing_product_outside_data_roots(
    tmp_path: Path,
    monkeypatch,
) -> None:
    outside_path = tmp_path / "private" / "secret.txt"
    outside_path.parent.mkdir()
    outside_path.write_text("not for distribution", encoding="utf-8")
    monkeypatch.setattr(distribution, "ROOT", tmp_path)
    scene = {
        "id": "scene-private",
        "products": {"original": {"secret": str(outside_path)}},
    }
    monkeypatch.setattr(distribution, "repository", FakeRepository(scene))
    client = TestClient(app)

    response = client.get("/api/v1/catalog/scenes/scene-private/assets")

    assert response.status_code == 500
    assert "secret.txt" not in response.text


def test_distribution_rejects_symlink_escaping_data_root(
    tmp_path: Path,
    monkeypatch,
) -> None:
    data_dir = tmp_path / "data" / "processed"
    data_dir.mkdir(parents=True)
    outside_path = tmp_path / "private" / "secret.txt"
    outside_path.parent.mkdir()
    outside_path.write_text("not for distribution", encoding="utf-8")
    asset_path = data_dir / "linked.txt"
    asset_path.symlink_to(outside_path)
    monkeypatch.setattr(distribution, "ROOT", tmp_path)
    scene = {
        "id": "scene-symlink",
        "products": {"original": {"secret": str(asset_path)}},
    }
    monkeypatch.setattr(distribution, "repository", FakeRepository(scene))
    client = TestClient(app)

    response = client.get("/api/v1/catalog/scenes/scene-symlink/assets")

    assert response.status_code == 500


def test_distribution_validation_requires_explicit_validation_status(monkeypatch) -> None:
    scene = {
        "id": "scene-2",
        "source": "provider",
        "provider_item_id": "item-2",
        "acquired_at": "2022-06-09T09:06:01Z",
        "quality_metadata": {"checks": ["checksum"]},
    }
    monkeypatch.setattr(distribution, "repository", FakeRepository(scene))
    client = TestClient(app)

    response = client.get("/api/v1/catalog/scenes/scene-2/quality")

    assert response.status_code == 200
    assert response.json()["validation_status"] == "pending"


def test_satellite_products_adapter_preserves_unknown_metadata_as_null(monkeypatch) -> None:
    scene = {
        "id": "earth-search:item-3",
        "source": "earth-search",
        "provider_item_id": "item-3",
        "acquired_at": "2022-06-09T09:06:01Z",
        "collection": "sentinel-2-c1-l2a",
        "cloud_cover": 4.2,
        "resolution_m": 10,
        "satellite_metadata": {"platform": "sentinel-2a", "sat:relative_orbit": 79},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[13.0, -9.0], [13.1, -9.0], [13.1, -9.1], [13.0, -9.0]]],
        },
    }
    monkeypatch.setattr(distribution, "repository", FakeRepository(scene))
    client = TestClient(app)

    response = client.get("/api/v1/satellite/products")

    assert response.status_code == 200
    product = response.json()[0]
    assert product["id"] == scene["id"]
    assert product["mission"] == "SENTINEL-2A"
    assert product["relativeOrbit"] == "79"
    assert product["cloudCoverPercent"] == 4.2
    assert product["sunElevationDeg"] is None
    assert product["downloadSizeMb"] is None
    assert product["footprintCoordinates"] == [
        [13.0, -9.0], [13.1, -9.0], [13.1, -9.1], [13.0, -9.0]
    ]


def test_satellite_search_saves_metadata_without_downloading_assets(monkeypatch) -> None:
    scene = {
        "id": "earth-search:item-4",
        "source": "earth-search",
        "provider_item_id": "item-4",
        "acquired_at": "2022-06-09T09:06:01Z",
        "collection": "sentinel-2-c1-l2a",
        "assets": {"B04": "https://example.invalid/b04.tif"},
    }
    fake_repository = FakeRepository(scene)
    monkeypatch.setattr(distribution, "repository", fake_repository)
    monkeypatch.setattr(distribution, "search_sentinel2", lambda *args: [scene])
    client = TestClient(app)

    response = client.get(
        "/api/v1/satellite/search?start=2022-01-01&end=2022-12-31&limit=20"
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["products"][0]["id"] == scene["id"]
    assert fake_repository.scene["id"] == scene["id"]
    assert "products" not in fake_repository.scene
