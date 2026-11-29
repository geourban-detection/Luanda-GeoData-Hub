from __future__ import annotations

import json
from pathlib import Path

from app.catalog.repository import PRODUCT_CATEGORIES, CatalogRepository
from app.core.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
TIMESERIES = ROOT / "metadata" / "sentinel2_timeseries.json"
PILOT_REPORT = ROOT / "data" / "geourban" / "pilot_acquisition_2020_2022.json"
COG_REPORT = ROOT / "data" / "geourban" / "pilot_cog_validation.json"


def local_path(value: str | Path | None) -> str | None:
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute():
        path = ROOT / path
    return str(path) if path.is_file() else None


def empty_products() -> dict[str, dict[str, str]]:
    return {category: {} for category in PRODUCT_CATEGORIES}


def register_timeseries(repository: CatalogRepository) -> None:
    report = json.loads(TIMESERIES.read_text(encoding="utf-8"))
    for result in report["results"]:
        if result.get("status") != "downloaded-and-validated":
            continue
        item_id = result["item_id"]
        spectral = local_path((result.get("spectral") or {}).get("path"))
        scl = local_path((result.get("scene_classification") or {}).get("path"))
        masked = local_path((result.get("cloud_masked_spectral") or {}).get("path"))
        source_assets = result.get("source_asset_urls") or {}
        products = empty_products()
        products["original"] = dict(source_assets)
        if spectral:
            products["clipped"]["spectral"] = spectral
        if scl:
            products["clipped"]["SCL"] = scl
        if masked:
            products["masked"]["spectral"] = masked
        scene = {
            **(repository.get_scene(item_id) or {}),
            "id": item_id,
            "source": "planetary-computer",
            "source_name": "Microsoft Planetary Computer",
            "collection": result.get("collection"),
            "provider_item_id": item_id,
            "acquired_at": result.get("acquisition_datetime"),
            "acquired_date": (result.get("acquisition_datetime") or "")[:10],
            "cloud_cover": result.get("catalog_cloud_cover_percent"),
            "resolution_m": 10,
            "crs": "EPSG:32733",
            "bbox": None,
            "aoi": {
                "type": "Feature",
                "properties": {"name": report["study_area"]["name"]},
                "geometry": result.get("aoi_wgs84"),
            },
            "assets": dict(source_assets),
            "products": products,
            "license": "Copernicus Sentinel Data Legal Notice",
            "renderable": bool(spectral),
        }
        repository.upsert_scenes([scene])


def register_pilot(repository: CatalogRepository) -> None:
    report = json.loads(PILOT_REPORT.read_text(encoding="utf-8"))
    cog_report = json.loads(COG_REPORT.read_text(encoding="utf-8"))
    cogs_by_scene: dict[str, dict[str, str]] = {}
    for cog in cog_report.get("cogs", []):
        if not cog.get("valid"):
            continue
        path = local_path(cog.get("path"))
        if path:
            cogs_by_scene.setdefault(cog["scene_id"], {})[cog["band"]] = path

    scenes = []
    for record in report["scenes"]:
        if record.get("status") not in ("completed", "partial"):
            continue
        scene_id = record["scene_id"]
        directory = ROOT / record["directory"]
        metadata_path = directory / "metadata.json"
        if not metadata_path.is_file():
            continue
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        band_records = record.get("band_records") or {}
        products = empty_products()
        for band, details in band_records.items():
            path = local_path(details.get("path"))
            if path:
                products["original"][band] = path
        products["cogs"] = cogs_by_scene.get(scene_id, {})
        preview = local_path(directory / "preview.png")
        if preview:
            products["previews"]["rgb"] = preview
        scene = {
            **(repository.get_scene(scene_id) or {}),
            "id": scene_id,
            "source": record["provider"],
            "source_name": (
                "Element84 Earth Search"
                if record["provider"] == "earth-search"
                else "Microsoft Planetary Computer"
            ),
            "collection": metadata.get("collection"),
            "provider_item_id": scene_id,
            "acquired_at": metadata.get("datetime"),
            "acquired_date": (metadata.get("datetime") or "")[:10],
            "resolution_m": 10,
            "crs": "EPSG:32733",
            "assets": {
                band: path
                for band, details in band_records.items()
                if (path := local_path(details.get("path")))
            },
            "products": products,
            "license": "Copernicus Sentinel Data Legal Notice",
            "renderable": bool(products["original"]),
            "local_directory": str(directory),
            "cogs": products["cogs"],
        }
        scenes.append(scene)
    if scenes:
        repository.upsert_scenes(scenes)
        for scene in scenes:
            repository.set_scene_products(scene["id"], "clipped", {})


def register_api_downloads(repository: CatalogRepository) -> None:
    for scene in repository.list_scenes(limit=500):
        acquired_date = scene.get("acquired_date")
        provider_item_id = scene.get("provider_item_id")
        if not acquired_date or not provider_item_id:
            continue
        raw_directory = (
            get_settings().raw_data_dir
            / "satellite"
            / "sentinel-2"
            / acquired_date
        )
        original = {}
        for band in ("B02", "B03", "B04", "B08", "SCL"):
            path = local_path(raw_directory / f"{provider_item_id}-{band}.tif")
            if path:
                original[band] = path
        if original:
            repository.register_scene_products(scene["id"], "original", original)


def main() -> None:
    repository = CatalogRepository(
        get_settings().catalog_data_dir / "hub_catalog.sqlite3"
    )
    register_timeseries(repository)
    register_pilot(repository)
    register_api_downloads(repository)
    print(
        json.dumps(
            {
                "scenes": len(repository.list_scenes(limit=500)),
                "registered_product_categories": list(PRODUCT_CATEGORIES),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
