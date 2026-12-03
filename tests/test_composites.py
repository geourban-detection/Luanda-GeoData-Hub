from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_origin

from app.processing.composites import make_multitemporal_rgb


def write_scene(directory: Path, name: str, red: int, cloudy: bool) -> dict[str, str]:
    profile = {
        "driver": "GTiff",
        "height": 4,
        "width": 4,
        "count": 1,
        "dtype": "uint16",
        "crs": "EPSG:4326",
        "transform": from_origin(13, -8, 0.01, 0.01),
        "nodata": 0,
    }
    paths = {}
    for band in ("B02", "B03", "B04"):
        path = directory / f"{name}-{band}.tif"
        with rasterio.open(path, "w", **profile) as target:
            target.write(np.full((1, 4, 4), red, dtype=np.uint16))
        paths[band] = str(path)
    scl_path = directory / f"{name}-SCL.tif"
    scl = np.full((1, 4, 4), 9 if cloudy else 4, dtype=np.uint16)
    profile["dtype"] = "uint16"
    with rasterio.open(scl_path, "w", **profile) as target:
        target.write(scl)
    paths["SCL"] = str(scl_path)
    return paths


def test_multitemporal_composite_fills_cloudy_pixels(tmp_path: Path) -> None:
    newest = write_scene(tmp_path, "newest", 200, cloudy=True)
    older = write_scene(tmp_path, "older", 80, cloudy=False)

    result = make_multitemporal_rgb([newest, older], tmp_path / "composite.tif")

    assert Path(result["path"]).is_file()
    with rasterio.open(result["path"]) as composite:
        data = composite.read()
    assert data.shape == (3, 4, 4)
    assert int(data[:, 0, 0].max()) == 80


def test_calibrated_composite_preserves_nodata_as_nan(tmp_path: Path) -> None:
    scene = write_scene(tmp_path, "cloudy", 200, cloudy=True)
    scene["calibrations"] = {band: (0.0001, 0.0) for band in ("B02", "B03", "B04")}

    result = make_multitemporal_rgb([scene], tmp_path / "calibrated.tif")

    with rasterio.open(result["path"]) as composite:
        data = composite.read()
        assert np.isnan(composite.nodata)
    assert np.isnan(data).all()
