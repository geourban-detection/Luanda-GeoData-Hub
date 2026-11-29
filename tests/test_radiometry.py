from __future__ import annotations

import numpy as np
import pytest
import rasterio

from app.processing.radiometry import RadiometricCalibration, convert_dn_to_reflectance


def test_dn_conversion_applies_offset_and_quantification(tmp_path) -> None:
    source = tmp_path / "dn.tif"
    destination = tmp_path / "reflectance.tif"
    profile = {
        "driver": "GTiff",
        "height": 2,
        "width": 2,
        "count": 1,
        "dtype": "uint16",
        "crs": "EPSG:32733",
        "transform": rasterio.transform.from_origin(300000, 9100000, 10, 10),
        "nodata": 0,
    }
    with rasterio.open(source, "w", **profile) as target:
        target.write(np.array([[0, 1000], [11000, 21000]], dtype=np.uint16), 1)

    calibration = RadiometricCalibration(
        quantification_value=10000,
        boa_add_offset=-1000,
        source="unit-test",
    )
    convert_dn_to_reflectance(source, destination, calibration)

    with rasterio.open(destination) as target:
        values = target.read(1)
        assert target.dtypes[0] == "float32"
        assert np.isnan(values[0, 0])
        assert values[0, 1] == pytest.approx(0.0)
        assert values[1, 0] == pytest.approx(1.0)
        assert values[1, 1] == pytest.approx(2.0)
        assert str(target.crs) == "EPSG:32733"
