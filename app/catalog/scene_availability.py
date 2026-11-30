from __future__ import annotations

from pathlib import Path
from typing import Any

import rasterio
from rasterio.windows import Window

DISPLAY_BANDS = ("B02", "B03", "B04", "B08", "SCL")
SPECTRAL_BAND_INDEXES = {"B02": 1, "B03": 2, "B04": 3, "B08": 4}
PRODUCT_ORDER = ("cogs", "clipped", "masked", "original")


def _local_path(value: Any) -> Path | None:
    if not isinstance(value, str) or value.startswith(("http://", "https://")):
        return None
    path = Path(value)
    return path if path.is_file() else None


def scene_band_assets(scene: dict[str, Any]) -> dict[str, dict[str, Any]]:
    products = scene.get("products") or {}
    assets = scene.get("assets") or {}
    resolved: dict[str, dict[str, Any]] = {}

    for band in DISPLAY_BANDS:
        category_order = (
            ("original", "clipped", "masked", "cogs")
            if band == "SCL"
            else PRODUCT_ORDER
        )
        for category in category_order:
            path = _local_path((products.get(category) or {}).get(band))
            if path:
                resolved[band] = {
                    "path": str(path),
                    "index": 1,
                    "reflectance_calibrated": (
                        band != "SCL"
                        and category == "cogs"
                        and path.stem.endswith("_reflectance")
                    ),
                }
                break
        if band not in resolved:
            path = _local_path(assets.get(band))
            if path:
                resolved[band] = {
                    "path": str(path),
                    "index": 1,
                    "reflectance_calibrated": False,
                }

    if "SCL" not in resolved:
        for category in PRODUCT_ORDER:
            path = _local_path((products.get(category) or {}).get("SCL"))
            if path:
                resolved["SCL"] = {"path": str(path), "index": 1}
                break

    if any(band not in resolved for band in DISPLAY_BANDS):
        for category in PRODUCT_ORDER:
            path = _local_path((products.get(category) or {}).get("spectral"))
            if not path:
                continue
            try:
                with rasterio.open(path) as dataset:
                    if dataset.count < len(SPECTRAL_BAND_INDEXES):
                        continue
            except rasterio.errors.RasterioError:
                continue
            for band, index in SPECTRAL_BAND_INDEXES.items():
                resolved.setdefault(
                    band,
                    {
                        "path": str(path),
                        "index": index,
                        "reflectance_calibrated": False,
                    },
                )
            break
    return resolved


def validate_scene_for_display(
    scene: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]] | None, str | None]:
    assets = scene_band_assets(scene)
    missing = [band for band in DISPLAY_BANDS if band not in assets]
    if missing:
        return None, f"Required local bands are missing: {', '.join(missing)}"

    reference_crs = None
    reference_shape = None
    for band in DISPLAY_BANDS:
        asset = assets[band]
        path = Path(asset["path"])
        expected_resolution = 20 if band == "SCL" else 10
        try:
            with rasterio.open(path) as dataset:
                index = asset["index"]
                if dataset.count < index:
                    return None, f"{band}: raster band {index} is missing"
                if dataset.crs is None:
                    return None, f"{band}: CRS is missing"
                if dataset.width < 1 or dataset.height < 1:
                    return None, f"{band}: raster dimensions are empty"
                if any(
                    abs(abs(value) - expected_resolution) > 0.01
                    for value in (dataset.transform.a, dataset.transform.e)
                ):
                    return None, f"{band}: expected {expected_resolution} m pixels"
                dataset.read(
                    index,
                    window=Window(0, 0, min(2, dataset.width), min(2, dataset.height)),
                )
                if band == "B02":
                    reference_crs = dataset.crs
                    reference_shape = (dataset.width, dataset.height)
                elif band != "SCL" and (
                    dataset.crs != reference_crs
                    or (dataset.width, dataset.height) != reference_shape
                ):
                    return None, f"{band}: grid does not match B02"
        except (OSError, rasterio.errors.RasterioError) as exc:
            return None, f"{band}: unreadable raster: {exc}"
    return assets, None
