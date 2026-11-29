from pathlib import Path

from app.catalog.repository import PRODUCT_CATEGORIES, CatalogRepository


def test_scene_product_categories_are_present_and_merge_on_upsert(
    tmp_path: Path,
) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    repository.upsert_scenes(
        [
            {
                "id": "scene-1",
                "source": "earth-search",
                "provider_item_id": "scene-1",
                "assets": {"B02": "https://example.test/B02.tif"},
            }
        ]
    )

    scene = repository.get_scene("scene-1")
    assert scene is not None
    assert set(scene["products"]) == set(PRODUCT_CATEGORIES)

    repository.register_scene_products(
        "scene-1",
        "original",
        {"B02": "data/raw/B02.tif"},
    )
    repository.register_scene_products(
        "scene-1",
        "masked",
        {"spectral": "data/processed/masked.tif"},
    )
    repository.upsert_scenes(
        [
            {
                "id": "scene-1",
                "source": "earth-search",
                "provider_item_id": "scene-1",
                "assets": {"B02": "https://example.test/new-B02.tif"},
            }
        ]
    )

    updated = repository.get_scene("scene-1")
    assert updated is not None
    assert updated["assets"]["B02"].endswith("new-B02.tif")
    assert updated["products"]["original"]["B02"] == "data/raw/B02.tif"
    assert updated["products"]["masked"]["spectral"] == "data/processed/masked.tif"
    repository.set_scene_products("scene-1", "clipped", {"B03": "clip.tif"})
    repository.set_scene_products("scene-1", "clipped", {})
    cleared = repository.get_scene("scene-1")
    assert cleared is not None
    assert cleared["products"]["clipped"] == {}


def test_scene_product_registration_rejects_unknown_category(tmp_path: Path) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    repository.upsert_scenes(
        [{"id": "scene-1", "source": "earth-search", "provider_item_id": "scene-1"}]
    )

    try:
        repository.register_scene_products("scene-1", "thumbnail", {"rgb": "a.png"})
    except ValueError as error:
        assert "thumbnail" in str(error)
    else:
        raise AssertionError("Unknown product categories must be rejected")
