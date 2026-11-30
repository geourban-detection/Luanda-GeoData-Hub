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
    reference_transform = None
    reference_bounds = None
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
                    reference_transform = dataset.transform
                    reference_bounds = dataset.bounds
                elif band != "SCL":
                    if (
                        dataset.crs != reference_crs
                        or (dataset.width, dataset.height) != reference_shape
                        or not dataset.transform.almost_equals(reference_transform)
                    ):
                        return None, f"{band}: grid does not match B02"
                else:
                    if dataset.crs != reference_crs:
                        return None, "SCL: CRS does not match B02"
                    assert reference_bounds is not None
                    bounds = dataset.bounds
                    overlap_width = max(
                        0.0,
                        min(reference_bounds.right, bounds.right)
                        - max(reference_bounds.left, bounds.left),
                    )
                    overlap_height = max(
                        0.0,
                        min(reference_bounds.top, bounds.top)
                        - max(reference_bounds.bottom, bounds.bottom),
                    )
                    reference_area = (
                        (reference_bounds.right - reference_bounds.left)
                        * (reference_bounds.top - reference_bounds.bottom)
                    )
                    if (
                        reference_area <= 0
                        or overlap_width * overlap_height / reference_area < 0.95
                    ):
                        return None, "SCL: grid does not cover the B02 footprint"
        except (OSError, rasterio.errors.RasterioError) as exc:
            return None, f"{band}: unreadable raster: {exc}"
    return assets, None
