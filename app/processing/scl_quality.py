from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.warp import reproject


@dataclass(frozen=True)
class SCLQualityPolicy:
    dilate_cloud_pixels: int = 0
    dilate_shadow_pixels: int = 0
    reject_unclassified: bool = True
    reject_defective: bool = True
    reject_snow: bool = True
    accept_water: bool = True
    accept_dark_areas: bool = True


def scl_masks(scl: np.ndarray, policy: SCLQualityPolicy) -> dict[str, np.ndarray]:
    source = np.asarray(scl)
    if (
        not np.issubdtype(source.dtype, np.integer)
        or np.any(source < 0)
        or np.any(source > 11)
    ):
        raise ValueError("SCL values must be in the 0-11 range")
    scl = source.astype(np.uint8, copy=False)

    no_data = np.isin(scl, (0,))
    defective = np.isin(scl, (1,))
    dark_area = np.isin(scl, (2,))
    cloud_shadow = np.isin(scl, (3,))
    vegetation = np.isin(scl, (4,))
    bare_soil = np.isin(scl, (5,))
    water = np.isin(scl, (6,))
    unclassified = np.isin(scl, (7,))
    cloud = np.isin(scl, (8, 9, 10))
    snow = np.isin(scl, (11,))
    valid_data = ~no_data

    if policy.dilate_cloud_pixels > 0:
        cloud = _dilate_binary(cloud, policy.dilate_cloud_pixels)
    if policy.dilate_shadow_pixels > 0:
        cloud_shadow = _dilate_binary(cloud_shadow, policy.dilate_shadow_pixels)

    invalid = no_data | cloud | cloud_shadow
    if policy.reject_unclassified:
        invalid |= unclassified
    if policy.reject_defective:
        invalid |= defective
    if policy.reject_snow:
        invalid |= snow
    if not policy.accept_water:
        invalid |= water
    if not policy.accept_dark_areas:
        invalid |= dark_area

    quality = np.zeros(scl.shape, dtype=np.uint8)
    quality[no_data] = 0
    quality[invalid & ~no_data] = 1
    quality[cloud] = 2
    quality[cloud_shadow] = 3
    quality[water & ~invalid] = 4
    uncertain = unclassified | dark_area
    quality[uncertain & ~invalid] = 5
    quality[
        (vegetation | bare_soil | (snow & ~invalid))
        & ~invalid
    ] = 6

    return {
        "valid_data_mask": valid_data.astype(np.uint8),
        "cloud_mask": cloud.astype(np.uint8),
        "cloud_shadow_mask": cloud_shadow.astype(np.uint8),
        "invalid_pixel_mask": invalid.astype(np.uint8),
        "water_mask": water.astype(np.uint8),
        "uncertain_pixel_mask": uncertain.astype(np.uint8),
        "snow_mask": snow.astype(np.uint8),
        "defective_mask": defective.astype(np.uint8),
        "dark_area_mask": dark_area.astype(np.uint8),
        "vegetation_mask": vegetation.astype(np.uint8),
        "bare_soil_mask": bare_soil.astype(np.uint8),
        "quality_mask": quality,
    }


def _dilate_binary(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return mask
    from scipy.ndimage import binary_dilation

    structure = np.zeros((2 * radius + 1, 2 * radius + 1), dtype=np.uint8)
    rr, cc = np.ogrid[
        -radius:radius + 1,
        -radius:radius + 1,
    ]
    structure[rr * rr + cc * cc <= radius * radius] = 1
    return binary_dilation(mask, structure=structure)


def read_scl_aligned(
    source_path: Path,
    reference_path: Path,
) -> tuple[np.ndarray, dict]:
    with rasterio.open(reference_path) as reference:
        destination = np.zeros(
            (reference.height, reference.width),
            dtype=np.uint8,
        )
        profile = reference.profile.copy()
        profile.update(
            dtype="uint8",
            count=1,
            nodata=0,
            compress="DEFLATE",
        )
        dst_transform = reference.transform
        dst_crs = reference.crs
    with rasterio.open(source_path) as source:
        reproject(
            source=rasterio.band(source, 1),
            destination=destination,
            src_transform=source.transform,
            src_crs=source.crs,
            dst_transform=dst_transform,
            dst_crs=dst_crs,
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
    return destination, profile


def write_mask(
    destination_path: Path,
    mask: np.ndarray,
    profile: dict,
    policy: SCLQualityPolicy,
    mask_name: str,
) -> dict:
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(destination_path, "w", **profile) as target:
        target.write(mask.astype(np.uint8), 1)
        target.update_tags(
            MASK_TYPE=mask_name,
            SOURCE="SCL",
            POLICY=str(asdict(policy)),
        )
    return {
        "path": str(destination_path),
        "dtype": "uint8",
        "mask_type": mask_name,
    }
