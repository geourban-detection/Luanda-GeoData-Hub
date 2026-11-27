from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject

SCL_CLEAR_CLASSES = (4, 5, 6)


def make_multitemporal_rgb(
    scene_asset_paths: Iterable[dict[str, str]],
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

    output = np.zeros((3, height, width), dtype=dtype)
    provenance = np.zeros((height, width), dtype="uint16")
    valid = np.zeros((height, width), dtype=bool)
    for index, record in enumerate(records, start=1):
        missing = [band for band in ("B02", "B03", "B04") if not record.get(band)]
        if missing:
            continue
        aligned = []
        for band in ("B02", "B03", "B04"):
            band_data = np.zeros((height, width), dtype=dtype)
            with rasterio.open(record[band]) as source:
                reproject(
                    source=rasterio.band(source, 1),
                    destination=band_data,
                    src_transform=source.transform,
                    src_crs=source.crs,
                    dst_transform=transform,
                    dst_crs=crs,
                    dst_nodata=0,
                    resampling=Resampling.bilinear,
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
        dtype=dtype,
        compress="deflate",
        nodata=0,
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
