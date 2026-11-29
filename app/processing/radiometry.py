from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio


@dataclass(frozen=True)
class RadiometricCalibration:
    quantification_value: int
    boa_add_offset: float | None
    source: str

    def apply(self, dn: np.ndarray) -> np.ndarray:
        if dn.dtype.kind not in "ui":
            raise TypeError("Radiometric conversion requires integer DN input")
        reflectance = dn.astype(np.float32)
        if self.boa_add_offset is not None:
            reflectance = (reflectance + np.float32(self.boa_add_offset)) / np.float32(
                self.quantification_value
            )
        else:
            reflectance = reflectance / np.float32(self.quantification_value)
        return reflectance


def calibration_from_metadata(
    metadata: dict[str, Any],
    band: str,
) -> RadiometricCalibration | None:
    scene_quantification = metadata.get("quantification_value")
    scene_offset = metadata.get("boa_add_offset")
    band_metadata = (metadata.get("bands") or {}).get(band) or {}
    quantification = band_metadata.get("quantification_value", scene_quantification)
    offset = band_metadata.get("boa_add_offset", scene_offset)
    if quantification is None:
        return None
    return RadiometricCalibration(
        quantification_value=int(quantification),
        boa_add_offset=None if offset is None else float(offset),
        source=f"metadata.json:{band}",
    )


def convert_dn_to_reflectance(
    source_path: Path,
    destination_path: Path,
    calibration: RadiometricCalibration,
) -> dict[str, Any]:
    if source_path == destination_path:
        raise ValueError("Source and destination rasters must be different")

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_path) as source:
        if source.dtypes[0] not in ("uint16", "int16", "uint32", "int32"):
            raise TypeError(f"Unsupported DN dtype: {source.dtypes[0]}")
        dn = source.read(1)
        profile = source.profile.copy()
        nodata = source.nodata
        profile.update(
            dtype="float32",
            count=1,
            nodata=np.nan,
            compress="DEFLATE",
        )
        reflectance = calibration.apply(dn)
        if nodata is not None:
            reflectance = np.where(dn == nodata, np.nan, reflectance)

    with rasterio.open(destination_path, "w", **profile) as target:
        target.write(reflectance.astype(np.float32), 1)
        target.update_tags(
            RADIOMETRIC_TRANSFORM="dn_to_boa_reflectance",
            BOA_QUANTIFICATION_VALUE=str(calibration.quantification_value),
            BOA_ADD_OFFSET=(
                str(calibration.boa_add_offset)
                if calibration.boa_add_offset is not None
                else "not_declared"
            ),
            CALIBRATION_SOURCE=calibration.source,
        )

    return {
        "path": str(destination_path),
        "dtype": "float32",
        "quantification_value": calibration.quantification_value,
        "boa_add_offset": calibration.boa_add_offset,
        "source": calibration.source,
    }
