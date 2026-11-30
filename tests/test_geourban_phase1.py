import json
from pathlib import Path

import pytest
import rasterio
from shapely.geometry import shape

from app.catalog.repository import CatalogRepository
from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
INVENTORY = ROOT / "data" / "pilot" / "geourban_phase1_inventory.json"
VALIDATION = ROOT / "data" / "pilot" / "geourban_phase1_validation.json"


def _phase1_rasters_available() -> bool:
    if not INVENTORY.is_file() or not VALIDATION.is_file():
        return False
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION.read_text(encoding="utf-8"))
    paths = [
        ROOT / product["prepared"][key]
        for product in inventory["products"]
        for key in ("rgb", "provenance")
    ]
    paths.extend(ROOT / cog["cog"] for cog in validation["cogs"])
    return all(path.is_file() for path in paths)


PHASE1_RASTERS_AVAILABLE = _phase1_rasters_available()
PHASE1_DATA_MISSING = "Phase 1 raster products are not present in this checkout"


def test_consolidated_aoi_is_valid_and_documented() -> None:
    path = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
    document = json.loads(path.read_text(encoding="utf-8"))
    feature = document["features"][0]

    geometry = shape(feature["geometry"])
    assert geometry.is_valid
    assert not geometry.is_empty
    assert document["crs"]["properties"]["name"].endswith("4326")
    assert feature["properties"]["epsg"] == 4326
    assert feature["properties"]["area_calculated_km2"] > 700
    assert feature["properties"]["origin"]


@pytest.mark.skipif(not PHASE1_RASTERS_AVAILABLE, reason=PHASE1_DATA_MISSING)
def test_phase1_real_pilot_products_exist_and_align() -> None:
    inventory = json.loads(
        (ROOT / "data" / "pilot" / "geourban_phase1_inventory.json").read_text(
            encoding="utf-8"
        )
    )
    assert [item["id"] for item in inventory["selected"]] == [
        "S2A_MSIL2A_20150805T091006_R050_T33LUL_20210411T181959",
        "S2B_T33LUL_20260822T092511_L2A",
    ]
    assert len(inventory["products"]) == 2

    descriptors = []
    for product in inventory["products"]:
        rgb = ROOT / product["prepared"]["rgb"]
        provenance = ROOT / product["prepared"]["provenance"]
        assert rgb.is_file()
        assert provenance.is_file()
        with rasterio.open(rgb) as dataset:
            descriptors.append(
                (
                    str(dataset.crs),
                    dataset.width,
                    dataset.height,
                    abs(dataset.transform.a),
                    abs(dataset.transform.e),
                    list(dataset.bounds),
                )
            )
    assert descriptors[0] == descriptors[1]


@pytest.mark.skipif(not PHASE1_RASTERS_AVAILABLE, reason=PHASE1_DATA_MISSING)
def test_phase1_cogs_are_validated() -> None:
    validation = json.loads(
        (ROOT / "data" / "pilot" / "geourban_phase1_validation.json").read_text(
            encoding="utf-8"
        )
    )
    assert len(validation["cogs"]) == 2
    for cog in validation["cogs"]:
        assert cog["valid"]
        assert cog["errors"] == []
        assert (ROOT / cog["cog"]).is_file()


@pytest.mark.skipif(not PHASE1_RASTERS_AVAILABLE, reason=PHASE1_DATA_MISSING)
def test_phase1_records_are_registered_in_local_catalog() -> None:
    settings = get_settings()
    repository = CatalogRepository(settings.catalog_data_dir / "hub_catalog.sqlite3")
    scene_2015 = repository.get_scene(
        "S2A_MSIL2A_20150805T091006_R050_T33LUL_20210411T181959"
    )
    scene_2026 = repository.get_scene(
        "S2B_T33LUL_20260822T092511_L2A"
    )

    assert scene_2015 is not None
    assert scene_2026 is not None
