from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

SCL_CLEAR_CLASSES = (4, 5, 6)


def make_multitemporal_rgb(
    scene_asset_paths: Iterable[dict[str, Any]],
    destination: Path,
    scl_asset_key: str = "SCL",
) -> dict[str, object]:
    records = [record for record in scene_asset_paths if record]
    if not records:
        raise ValueError("At least one scene is required")

    first_record = records[0]
    if not all(first_record.get(band) for band in ("B02", "B03", "B04")):
        raise ValueError("The newest scene must provide B02, B03 and B04")

    with rasterio.open(first_record["B04"]) as reference:
        profile = reference.profile.copy()
        height, width = reference.height, reference.width
        transform = reference.transform
        crs = reference.crs
        dtype = reference.dtypes[0]

    calibrated = any(record.get("calibrations") for record in records)
    if calibrated:
        for record in records:
            calibrations = record.get("calibrations") or {}
            missing_calibration = [
                band for band in ("B02", "B03", "B04")
                if band not in calibrations
            ]
            if missing_calibration:
                raise ValueError(
                    "Calibrated composite scenes require calibration for "
                    + ", ".join(missing_calibration)
                )
    output_dtype = "float32" if calibrated else dtype
    nodata = np.nan if calibrated else 0
    fill_value = np.nan if calibrated else 0
    output = np.full((3, height, width), fill_value, dtype=output_dtype)
    provenance = np.zeros((height, width), dtype="uint16")
    valid = np.zeros((height, width), dtype=bool)
    for index, record in enumerate(records, start=1):
        missing = [band for band in ("B02", "B03", "B04") if not record.get(band)]
        if missing:
            continue
        aligned = []
        for band in ("B02", "B03", "B04"):
            band_data = np.zeros(
                (height, width),
                dtype=output_dtype,
            )
            with rasterio.open(record[band]) as source:
                source_nodata = source.nodata
                reproject(
                    source=rasterio.band(source, 1),
                    destination=band_data,
                    src_transform=source.transform,
                    src_crs=source.crs,
                    src_nodata=source_nodata,
                    dst_transform=transform,
                    dst_crs=crs,
                    dst_nodata=(np.nan if calibrated else 0),
                    resampling=Resampling.bilinear,
                )
                if calibrated:
                    calibration = (record.get("calibrations") or {}).get(band)
                    if calibration is not None:
                        scale, offset = (float(calibration[0]), float(calibration[1]))
                        band_data = band_data.astype(np.float32) * scale + offset
                    if source_nodata is not None:
                        band_data = np.where(
                            np.isnan(band_data),
                            np.nan,
                            band_data,
                        )
            aligned.append(band_data)
        rgb = np.stack(aligned)

        if record.get(scl_asset_key) and Path(record[scl_asset_key]).is_file():
            scl = np.zeros((height, width), dtype="uint16")
            with rasterio.open(record[scl_asset_key]) as source:
                reproject(
                    source=rasterio.band(source, 1),
                    destination=scl,
                    src_transform=source.transform,
                    src_crs=source.crs,
                    dst_transform=transform,
                    dst_crs=crs,
                    dst_nodata=0,
                    resampling=Resampling.nearest,
                )
            clear = np.isin(scl, SCL_CLEAR_CLASSES)
        else:
            clear = np.any(rgb != 0, axis=0)

        take = clear & ~valid
        output[:, take] = rgb[:, take]
        valid |= take
        provenance[take] = index

    profile.update(
        driver="GTiff",
        count=3,
        dtype=output_dtype,
        compress="deflate",
        nodata=nodata,
    )
    destination.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(destination, "w", **profile) as target:
        target.write(output)
        target.update_tags(
            COMPOSITE_TYPE="multitemporal_rgb",
            TEMPORAL_LIMITS="Scenes mixed by validity; not a single acquisition",
            CLEAR_SCL_CLASSES="4,5,6",
        )
    return {
        "path": str(destination),
        "width": width,
        "height": height,
        "crs": str(crs),
        "valid_pixel_fraction": float(valid.mean()),
        "dtype": str(dtype),
    }
