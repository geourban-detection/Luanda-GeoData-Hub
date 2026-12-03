from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from app.processing.harmonization import validate_common_grid


def _write_raster(path: Path, *, x_offset: float = 500_000) -> None:
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=3,
        count=1,
        dtype="float32",
        crs="EPSG:32733",
        transform=from_origin(x_offset, 9_000_000, 10, 10),
    ) as dataset:
        dataset.write(np.ones((3, 4), dtype="float32"), 1)


def test_validate_common_grid_accepts_matching_10m_rasters(tmp_path: Path) -> None:
    first = tmp_path / "B04.tif"
    second = tmp_path / "B08.tif"
    _write_raster(first)
    _write_raster(second)

    grid = validate_common_grid({"B04": first, "B08": second})

    assert grid["crs"].to_string() == "EPSG:32733"
    assert grid["resolution"] == [10.0, 10.0]
    assert (grid["width"], grid["height"]) == (4, 3)


def test_validate_common_grid_rejects_shifted_pixels(tmp_path: Path) -> None:
    first = tmp_path / "B04.tif"
    shifted = tmp_path / "B08.tif"
    _write_raster(first)
    _write_raster(shifted, x_offset=500_010)

    with pytest.raises(ValueError, match="does not match the common grid"):
        validate_common_grid({"B04": first, "B08": shifted})


def test_validate_common_grid_requires_10m_resolution(tmp_path: Path) -> None:
    path = tmp_path / "B11.tif"
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=4,
        height=3,
        count=1,
        dtype="float32",
        crs="EPSG:32733",
        transform=from_origin(500_000, 9_000_000, 20, 20),
    ) as dataset:
        dataset.write(np.ones((3, 4), dtype="float32"), 1)

    with pytest.raises(ValueError, match="must be 10 m"):
        validate_common_grid({"B11": path})
