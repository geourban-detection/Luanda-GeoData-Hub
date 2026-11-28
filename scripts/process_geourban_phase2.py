from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.warp import reproject, transform_geom

ROOT = Path(__file__).resolve().parents[1]
AOI_PATH = ROOT / "data" / "geourban" / "aoi-central-luanda-pilot.geojson"
ACQUISITION_REPORT = ROOT / "data" / "phase2" / "acquisition_2020_2025.json"
SCL_CLEAR = (4, 5, 6)
BANDS = ("B02", "B03", "B04", "B08")


def load_aoi() -> dict:
    document = json.loads(AOI_PATH.read_text(encoding="utf-8"))
    return document["features"][0]


def read_source_band(
    asset_record: dict,
    band_name: str,
    target_profile: dict,
) -> np.ndarray:
    path = ROOT / asset_record["path"]
    band_index = {
        "B02": 1,
        "B03": 2,
        "B04": 3,
        "B08": 4,
    }[band_name]
    destination = np.zeros(
        (target_profile["height"], target_profile["width"]),
        dtype="uint16",
    )
    with rasterio.open(path) as source:
        if source.count >= 4:
            source_array = rasterio.band(source, band_index)
            src_transform = source.transform
            src_crs = source.crs
            reproject(
                source=source_array,
                destination=destination,
                src_transform=src_transform,
                src_crs=src_crs,
                dst_transform=target_profile["transform"],
                dst_crs=target_profile["crs"],
                dst_nodata=0,
                resampling=Resampling.bilinear,
            )
        else:
            reproject(
                source=rasterio.band(source, 1),
                destination=destination,
                src_transform=source.transform,
                src_crs=source.crs,
                dst_transform=target_profile["transform"],
                dst_crs=target_profile["crs"],
                dst_nodata=0,
                resampling=Resampling.bilinear,
            )
    return destination


def read_scl(asset_record: dict, target_profile: dict) -> np.ndarray:
    path = ROOT / asset_record["path"]
    destination = np.zeros(
        (target_profile["height"], target_profile["width"]),
        dtype="uint16",
    )
    with rasterio.open(path) as source:
        reproject(
            source=rasterio.band(source, 1),
            destination=destination,
            src_transform=source.transform,
            src_crs=source.crs,
            dst_transform=target_profile["transform"],
            dst_crs=target_profile["crs"],
            dst_nodata=0,
            resampling=Resampling.nearest,
        )
    return destination


def get_reference_profile(acquisition: dict) -> dict:
    for scene in acquisition["scenes"]:
        spectral = scene["assets"]["B02"]
        if "path" not in spectral:
            continue
        path = ROOT / spectral["path"]
        if not path.is_file():
            continue
        with rasterio.open(path) as source:
            profile = source.profile.copy()
            if source.count >= 4:
                return profile
    raise ValueError("No readable 10 m reference raster found")


def process_year(year: str, acquisition: dict) -> dict:
    prepared = ROOT / "data" / "phase2" / "prepared" / year
    prepared.mkdir(parents=True, exist_ok=True)

    reference_profile = get_reference_profile(acquisition)
    reference_profile.update(
        driver="GTiff",
        dtype="uint16",
        count=4,
        compress="DEFLATE",
        nodata=0,
    )

    aoi_feature = load_aoi()
    aoi_geometry = transform_geom(
        "EPSG:4326",
        reference_profile["crs"],
        aoi_feature["geometry"],
    )
    aoi_mask = ~geometry_mask(
        [aoi_geometry],
        out_shape=(reference_profile["height"], reference_profile["width"]),
        transform=reference_profile["transform"],
        invert=False,
    )

    scene_arrays: list[np.ndarray] = []
    provenance_ids: list[int] = []
    scene_dates: dict[int, str] = {}
    clear_fractions: dict[str, float] = {}

    for index, scene in enumerate(acquisition["scenes"], start=1):
        assets = scene["assets"]
        if any(asset not in assets or "path" not in assets[asset] for asset in (*BANDS, "SCL")):
            continue
        four_band = np.stack(
            [
                read_source_band(assets[band], band, reference_profile)
                for band in BANDS
            ]
        )
        scl = read_scl(assets["SCL"], reference_profile)
        clear = np.isin(scl, SCL_CLEAR) & aoi_mask
        for band_index in range(four_band.shape[0]):
            four_band[band_index, ~clear] = 0
        scene_arrays.append(four_band)
        provenance_ids.append(index)
        scene_dates[index] = scene["datetime"] or ""
        clear_fractions[scene["id"]] = float(clear.mean())

    if not scene_arrays:
        raise ValueError(f"No complete scenes available for {year}")

    stack = np.stack(scene_arrays)
    valid = stack > 0
    median = np.zeros(stack.shape[1:], dtype="uint16")
    provenance = np.zeros(stack.shape[2:], dtype="uint16")
    date_code = np.zeros(stack.shape[2:], dtype="uint32")

    for band_index in range(stack.shape[1]):
        band_stack = np.where(valid[:, band_index], stack[:, band_index], np.nan)
        band_valid = valid[:, band_index].any(axis=0)
        with np.errstate(invalid="ignore", over="ignore"):
            band_median = np.nanmedian(band_stack, axis=0)
        median[band_index] = np.where(
            band_valid,
            np.nan_to_num(band_median, nan=0.0).astype("uint16"),
            0,
        )

        distances = np.where(
            valid[:, band_index],
            np.abs(stack[:, band_index].astype("float32") - median[band_index].astype("float32")),
            np.inf,
        )
        valid_any = band_valid
        nearest = np.full(valid_any.shape, 0, dtype="uint16")
        if valid_any.any():
            nearest_indices = np.argmin(distances, axis=0).astype("uint16")
            np.copyto(nearest, nearest_indices, where=valid_any)
        if band_index == 2:
            provenance[:] = np.where(
                valid_any,
                np.array(provenance_ids)[nearest],
                0,
            )
            day_epoch = np.zeros(len(provenance_ids) + 1, dtype="uint32")
            for identifier in provenance_ids:
                day_epoch[identifier] = int(
                    scene_dates[identifier][:10].replace("-", "")
                )
            date_code[:] = day_epoch[provenance]

    valid_all = np.any(valid, axis=(0, 1))

    four_band_path = prepared / f"{year}-median-B02-B03-B04-B08.tif"
    profile = reference_profile.copy()
    profile.update(count=4)
    with rasterio.open(four_band_path, "w", **profile) as target:
        target.write(median)
        target.update_tags(
            COMPOSITE_METHOD="per-band median",
            CLEAR_SCL_CLASSES="4,5,6",
            TEMPORAL_LIMITS=f"{year} independent annual composition",
        )

    rgb_path = prepared / f"{year}-median-RGB.tif"
    rgb_profile = profile.copy()
    rgb_profile.update(count=3)
    rgb = median[[2, 1, 0]]
    with rasterio.open(rgb_path, "w", **rgb_profile) as target:
        target.write(rgb)

    valid_path = prepared / f"{year}-valid-mask.tif"
    valid_profile = profile.copy()
    valid_profile.update(
        count=1,
        dtype="uint8",
    )
    with rasterio.open(valid_path, "w", **valid_profile) as target:
        target.write(valid_all.astype("uint8"), 1)

    provenance_path = prepared / f"{year}-provenance.tif"
    provenance_profile = profile.copy()
    provenance_profile.update(
        count=1,
        dtype="uint16",
    )
    with rasterio.open(provenance_path, "w", **provenance_profile) as target:
        target.write(provenance, 1)
        target.update_tags(
            provenance_table=json.dumps(
                {
                    str(identifier): {
                        "scene_id": acquisition["scenes"][identifier - 1]["id"],
                        "datetime": scene_dates[identifier],
                    }
                    for identifier in provenance_ids
                },
                ensure_ascii=False,
            )
        )

    date_path = prepared / f"{year}-observation-date.tif"
    date_profile = provenance_profile.copy()
    date_profile.update(dtype="uint32")
    with rasterio.open(date_path, "w", **date_profile) as target:
        target.write(date_code, 1)

    return {
        "year": year,
        "scene_count": len(scene_arrays),
        "clear_fractions": clear_fractions,
        "valid_pixel_fraction": float(valid_all.mean()),
        "products": {
            "four_band": str(four_band_path.relative_to(ROOT)).replace("\\", "/"),
            "rgb": str(rgb_path.relative_to(ROOT)).replace("\\", "/"),
            "valid_mask": str(valid_path.relative_to(ROOT)).replace("\\", "/"),
            "provenance": str(provenance_path.relative_to(ROOT)).replace("\\", "/"),
            "observation_date": str(date_path.relative_to(ROOT)).replace("\\", "/"),
        },
        "provenance_table": {
            str(identifier): {
                "scene_id": acquisition["scenes"][identifier - 1]["id"],
                "datetime": scene_dates[identifier],
            }
            for identifier in provenance_ids
        },
    }


def main() -> None:
    report = json.loads(ACQUISITION_REPORT.read_text(encoding="utf-8"))
    products = {}
    for year in ("2020", "2025"):
        products[year] = process_year(year, report["years"][year])

    common_valid = None
    descriptors = {}
    for year, product in products.items():
        valid_path = ROOT / product["products"]["valid_mask"]
        with rasterio.open(valid_path) as dataset:
            mask = dataset.read(1).astype(bool)
            descriptors[year] = {
                "crs": str(dataset.crs),
                "width": dataset.width,
                "height": dataset.height,
                "resolution": [abs(dataset.transform.a), abs(dataset.transform.e)],
                "bounds": list(dataset.bounds),
            }
            common_valid = mask if common_valid is None else common_valid & mask

    common_fraction = (
        float(common_valid.mean()) if common_valid is not None else 0.0
    )
    geod_area = float(
        common_valid.sum()
        * abs(descriptors["2020"]["resolution"][0])
        * abs(descriptors["2020"]["resolution"][1])
    ) / 1_000_000

    output = ROOT / "data" / "phase2" / "composites_2020_2025.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    report_output = {
        "generated_at": datetime.now(UTC).isoformat(),
        "method": "per-band median; provenance points to nearest valid scene to the median",
        "products": products,
        "comparability": {
            "same_crs": descriptors["2020"]["crs"] == descriptors["2025"]["crs"],
            "same_dimensions": (
                (descriptors["2020"]["width"], descriptors["2020"]["height"])
                == (descriptors["2025"]["width"], descriptors["2025"]["height"])
            ),
            "same_resolution": (
                descriptors["2020"]["resolution"] == descriptors["2025"]["resolution"]
            ),
            "same_bounds": descriptors["2020"]["bounds"] == descriptors["2025"]["bounds"],
            "descriptors": descriptors,
            "common_valid_fraction": common_fraction,
            "common_valid_area_km2": geod_area,
        },
    }
    output.write_text(
        json.dumps(report_output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report_output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
