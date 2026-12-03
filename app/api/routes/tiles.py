from __future__ import annotations

import hashlib
import json
import time
from io import BytesIO
from pathlib import Path
from threading import Lock

import numpy as np
import rasterio
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from PIL import Image
from rasterio.enums import Resampling

from app.api.routes.catalog import repository
from app.catalog.scene_availability import scene_band_assets
from app.core.config import get_settings

router = APIRouter(prefix="/api/tiles", tags=["tiles"])
settings = get_settings()
TILE_CACHE_DIR = settings.cache_data_dir / "tiles"
TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
TILE_CACHE_TTL_SECONDS = 24 * 60 * 60
TILE_CACHE_MAX_BYTES = 2 * 1024 * 1024 * 1024
REFLECTANCE_LOW_PERCENTILE = 2
REFLECTANCE_HIGH_PERCENTILE = 98
STRETCH_SAMPLE_SIZE = 512
STRETCH_CACHE_TTL_SECONDS = 60 * 60
VISUALIZATION_SCENE_IDS = (
    "S2A_T33LUL_20200719T092922_L2A",
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636",
)
REFLECTANCE_BANDS = ("B02", "B03", "B04", "B08")
RGB_BANDS = ("B04", "B03", "B02")
_REFLECTANCE_STRETCH_LOCK = Lock()
_REFLECTANCE_STRETCH_CACHE: (
    tuple[tuple[float, float], dict[str, tuple[float, float]]] | None
) = None
_REFLECTANCE_STRETCH_CACHE_EXPIRES = 0.0
_SCENE_STRETCH_CACHE: dict[
    str, tuple[tuple[float, float], dict[str, tuple[float, float]]]
] = {}
_SCENE_STRETCH_CACHE_EXPIRES: dict[str, float] = {}
VERIFIED_SCENE_CALIBRATIONS = {
    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636": (
        1 / 10000,
        -1000 / 10000,
    ),
}
SCL_PALETTE = np.zeros((12, 4), dtype=np.uint8)
SCL_PALETTE[1:12] = [
    (230, 35, 35, 255),
    (74, 74, 74, 255),
    (150, 94, 62, 255),
    (48, 158, 70, 255),
    (200, 176, 130, 255),
    (50, 110, 220, 255),
    (165, 115, 190, 255),
    (228, 213, 122, 255),
    (245, 245, 245, 255),
    (185, 125, 210, 255),
    (225, 235, 245, 255),
]


def _scene_band_calibration(scene: dict, band: str) -> tuple[float, float]:
    asset = scene_band_assets(scene).get(band)
    if asset and asset.get("reflectance_calibrated"):
        return 1.0, 0.0

    directory = scene.get("local_directory")
    metadata_path = Path(directory) / "metadata.json" if directory else None
    metadata = {}
    if metadata_path and metadata_path.is_file():
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    band_metadata = (metadata.get("bands") or {}).get(band) or {}
    scale = band_metadata.get("quantification_value")
    offset = band_metadata.get("boa_add_offset")
    if scale is not None and offset is not None:
        if float(scale) > 1:
            quantification = float(scale)
            return 1.0 / quantification, float(offset) / quantification
        return float(scale), float(offset)

    # PC omits raster:bands; the product XML declares Q=10000 and BOA offset=-1000.
    verified = VERIFIED_SCENE_CALIBRATIONS.get(scene.get("id"))
    if verified is not None and band in REFLECTANCE_BANDS:
        return verified

    # Unknown calibration is never presented as reflectance; DN is stretched for display only.
    return 1.0, 0.0


def _reflectance_to_display(
    values: np.ndarray,
    scale: float,
    offset: float,
    display_range: tuple[float, float],
    contrast: int = 100,
    brightness: int = 0,
    gamma: int = 100,
) -> np.ndarray:
    reflectance = values.astype(np.float64) * scale + offset
    low, high = display_range
    if not np.isfinite(low) or not np.isfinite(high) or high <= low:
        raise ValueError("Reflectance display range must be finite and increasing")
    normalized = (reflectance - low) / (high - low)
    normalized = np.clip(
        (normalized - 0.5) * (contrast / 100) + 0.5 + brightness / 100,
        0,
        1,
    )
    normalized = np.power(normalized, 100 / gamma)
    rounding_epsilon = np.finfo(np.float64).eps * 255
    return np.floor(normalized * 255 + 0.5 + rounding_epsilon).astype(np.uint8)


def _sampled_reflectance_values(
    scene: dict,
    band: str,
) -> np.ndarray:
    asset = scene_band_assets(scene).get(band)
    if asset is None:
        raise HTTPException(
            status_code=503,
            detail=f"Local {band} raster is not available for display statistics",
        )

    scale, offset = _scene_band_calibration(scene, band)
    raster_path = Path(asset["path"])
    with rasterio.open(raster_path) as dataset:
        height = min(dataset.height, STRETCH_SAMPLE_SIZE)
        width = min(dataset.width, STRETCH_SAMPLE_SIZE)
        values = dataset.read(
            asset["index"],
            out_shape=(height, width),
            resampling=Resampling.nearest,
        )
        valid = np.isfinite(values)
        if dataset.nodata is not None and not np.isnan(dataset.nodata):
            valid &= values != dataset.nodata
        reflectance = values[valid].astype(np.float32) * scale + offset
    if not reflectance.size:
        raise HTTPException(
            status_code=503,
            detail=f"No valid {band} pixels are available for display statistics",
        )
    return reflectance


def _compute_shared_reflectance_stretches(
) -> tuple[tuple[float, float], dict[str, tuple[float, float]]]:
    samples_by_band: dict[str, list[np.ndarray]] = {
        band: [] for band in REFLECTANCE_BANDS
    }
    for scene_id in VISUALIZATION_SCENE_IDS:
        scene = repository.get_scene(scene_id)
        if scene is None:
            raise HTTPException(
                status_code=503,
                detail=f"Authorized scene {scene_id} is not available for display statistics",
            )
        for band in REFLECTANCE_BANDS:
            samples_by_band[band].append(_sampled_reflectance_values(scene, band))

    # Pool both scenes so temporal comparisons use a consistent display scale.
    band_ranges = {
        band: tuple(
            float(value)
            for value in np.percentile(
                np.concatenate(samples),
                [REFLECTANCE_LOW_PERCENTILE, REFLECTANCE_HIGH_PERCENTILE],
            )
        )
        for band, samples in samples_by_band.items()
    }
    rgb_samples = np.concatenate(
        [sample for band in RGB_BANDS for sample in samples_by_band[band]]
    )
    rgb_range = tuple(
        float(value)
        for value in np.percentile(
            rgb_samples,
            [REFLECTANCE_LOW_PERCENTILE, REFLECTANCE_HIGH_PERCENTILE],
        )
    )
    return rgb_range, band_ranges


def _shared_reflectance_stretches(
) -> tuple[tuple[float, float], dict[str, tuple[float, float]]]:
    global _REFLECTANCE_STRETCH_CACHE, _REFLECTANCE_STRETCH_CACHE_EXPIRES
    now = time.time()
    if (
        _REFLECTANCE_STRETCH_CACHE is None
        or now >= _REFLECTANCE_STRETCH_CACHE_EXPIRES
    ):
        with _REFLECTANCE_STRETCH_LOCK:
            now = time.time()
            if (
                _REFLECTANCE_STRETCH_CACHE is None
                or now >= _REFLECTANCE_STRETCH_CACHE_EXPIRES
            ):
                _REFLECTANCE_STRETCH_CACHE = _compute_shared_reflectance_stretches()
                _REFLECTANCE_STRETCH_CACHE_EXPIRES = (
                    now + STRETCH_CACHE_TTL_SECONDS
                )
    return _REFLECTANCE_STRETCH_CACHE


def _scene_reflectance_stretches(
    scene: dict,
) -> tuple[tuple[float, float], dict[str, tuple[float, float]]]:
    if scene.get("id") in VISUALIZATION_SCENE_IDS:
        return _shared_reflectance_stretches()
    scene_id = str(scene.get("id"))
    now = time.time()
    cached = _SCENE_STRETCH_CACHE.get(scene_id)
    expires = _SCENE_STRETCH_CACHE_EXPIRES.get(scene_id, 0.0)
    if cached is not None and now < expires:
        return cached
    samples = {
        band: _sampled_reflectance_values(scene, band)
        for band in REFLECTANCE_BANDS
    }
    band_ranges = {
        band: tuple(
            float(value)
            for value in np.percentile(
                samples[band],
                [REFLECTANCE_LOW_PERCENTILE, REFLECTANCE_HIGH_PERCENTILE],
            )
        )
        for band in REFLECTANCE_BANDS
    }
    rgb_samples = np.concatenate([samples[band] for band in RGB_BANDS])
    rgb_range = tuple(
        float(value)
        for value in np.percentile(
            rgb_samples,
            [REFLECTANCE_LOW_PERCENTILE, REFLECTANCE_HIGH_PERCENTILE],
        )
    )
    result = rgb_range, band_ranges
    _SCENE_STRETCH_CACHE[scene_id] = result
    _SCENE_STRETCH_CACHE_EXPIRES[scene_id] = now + STRETCH_CACHE_TTL_SECONDS
    return result


def _tile_cache_path(key: str) -> Path:
    safe_key = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return TILE_CACHE_DIR / f"{safe_key}.png"


def _read_cached_tile(cache_path: Path) -> bytes | None:
    if not cache_path.is_file():
        return None
    if time.time() - cache_path.stat().st_mtime > TILE_CACHE_TTL_SECONDS:
        cache_path.unlink(missing_ok=True)
        return None
    return cache_path.read_bytes()


def _cleanup_tile_cache() -> None:
    now = time.time()
    files = sorted(
        (path for path in TILE_CACHE_DIR.glob("*.png") if path.is_file()),
        key=lambda path: path.stat().st_mtime,
    )
    total = sum(path.stat().st_size for path in files)
    for path in files:
        stale = now - path.stat().st_mtime > TILE_CACHE_TTL_SECONDS
        over_limit = total > TILE_CACHE_MAX_BYTES
        if stale or over_limit:
            size = path.stat().st_size
            path.unlink(missing_ok=True)
            total -= size


def _write_cached_tile(cache_path: Path, content: bytes) -> None:
    _cleanup_tile_cache()
    cache_path.write_bytes(content)


def _compose_rgb_tile(
    band_values: dict[str, np.ndarray],
    calibrations: dict[str, tuple[float, float]],
    display_range: tuple[float, float],
    contrast: int = 100,
    brightness: int = 0,
    gamma: int = 100,
) -> np.ndarray:
    return np.stack(
        [
            _reflectance_to_display(
                band_values[band],
                *calibrations[band],
                display_range,
                contrast,
                brightness,
                gamma,
            )
            for band in RGB_BANDS
        ],
        axis=2,
    )


def _apply_alpha(image: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    if mask is not None:
        image[:, :, 3] = (
            image[:, :, 3].astype(np.uint16) * mask.astype(np.uint16) // 255
        ).astype(np.uint8)
    return image


def _render_scl(values: np.ndarray, mask: np.ndarray | None) -> Image.Image:
    classes = values.astype(np.uint8)
    rgba = np.zeros((*classes.shape, 4), dtype=np.uint8)
    valid = classes < len(SCL_PALETTE)
    rgba[valid] = SCL_PALETTE[classes[valid]]
    return Image.fromarray(_apply_alpha(rgba, mask))


def _transparent_tile_response() -> Response:
    output = BytesIO()
    Image.new("RGBA", (256, 256), (0, 0, 0, 0)).save(output, format="PNG")
    return Response(content=output.getvalue(), media_type="image/png")


@router.get("/{scene_id}/rgb/{z}/{x}/{y}.png")
def get_scene_rgb_tile(
    scene_id: str,
    z: int,
    x: int,
    y: int,
    contrast: int = Query(100, ge=50, le=200),
    brightness: int = Query(0, ge=-25, le=25),
    gamma: int = Query(100, ge=50, le=200),
) -> Response:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    bands = RGB_BANDS
    raster_assets = scene_band_assets(scene)
    if not all(band in raster_assets for band in bands):
        raise HTTPException(status_code=404, detail="Local RGB bands not available")

    cache_path = _tile_cache_path(
        f"{scene_id}|rgb|v3|{contrast}|{brightness}|{gamma}|{z}|{x}|{y}"
    )
    cached = _read_cached_tile(cache_path)
    if cached is not None:
        return Response(content=cached, media_type="image/png")

    try:
        from rio_tiler.errors import TileOutsideBounds
        from rio_tiler.io import COGReader

        band_values: dict[str, np.ndarray] = {}
        calibrations: dict[str, tuple[float, float]] = {}
        masks = []
        for band in bands:
            asset = raster_assets[band]
            with COGReader(asset["path"]) as cog:
                try:
                    tile, mask = cog.tile(
                        x,
                        y,
                        z,
                        indexes=asset["index"],
                        resampling_method="bilinear",
                    )
                except TileOutsideBounds:
                    return _transparent_tile_response()
            band_values[band] = tile[0]
            calibrations[band] = _scene_band_calibration(scene, band)
            if mask is not None:
                masks.append(mask)

        rgb_range, _ = _scene_reflectance_stretches(scene)
        rgb = _compose_rgb_tile(
            band_values,
            calibrations,
            rgb_range,
            contrast,
            brightness,
            gamma,
        )
        alpha = np.minimum.reduce(masks) if masks else np.full(rgb.shape[:2], 255)
        rgba = np.dstack((rgb, alpha))
        output = BytesIO()
        Image.fromarray(rgba, "RGBA").save(output, format="PNG")
        _write_cached_tile(cache_path, output.getvalue())
        return Response(content=output.getvalue(), media_type="image/png")
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="rio-tiler is not installed",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to render RGB tile: {exc}",
        ) from exc


@router.get("/{scene_id}/{band}/{z}/{x}/{y}.png")
def get_scene_band_tile(
    scene_id: str,
    band: str,
    z: int,
    x: int,
    y: int,
    contrast: int = Query(100, ge=50, le=200),
    brightness: int = Query(0, ge=-25, le=25),
    gamma: int = Query(100, ge=50, le=200),
) -> Response:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    band = band.upper()
    if band not in {*REFLECTANCE_BANDS, "SCL"}:
        raise HTTPException(status_code=404, detail="Band not available for display")
    asset = scene_band_assets(scene).get(band)
    if asset is None:
        raise HTTPException(status_code=404, detail="Local band not available")
    cache_suffix = (
        "categorical"
        if band == "SCL"
        else f"reflectance-v3-c{contrast}-b{brightness}-g{gamma}"
    )
    cache_path = _tile_cache_path(
        f"{scene_id}|{band}|{cache_suffix}|{z}|{x}|{y}"
    )
    cached = _read_cached_tile(cache_path)
    if cached is not None:
        return Response(
            content=cached,
            media_type="image/png",
        )
    try:
        from rio_tiler.errors import TileOutsideBounds
        from rio_tiler.io import COGReader

        with COGReader(asset["path"]) as cog:
            try:
                tile, mask = cog.tile(
                    x,
                    y,
                    z,
                    indexes=asset["index"],
                    resampling_method=(
                        "nearest" if band == "SCL" else "bilinear"
                    ),
                )
            except TileOutsideBounds:
                return _transparent_tile_response()
            values = tile[0]
            if band == "SCL":
                image = _render_scl(values, mask)
            else:
                scale, offset = _scene_band_calibration(scene, band)
                _, band_ranges = _scene_reflectance_stretches(scene)
                gray = _reflectance_to_display(
                    values,
                    scale,
                    offset,
                    band_ranges[band],
                    contrast,
                    brightness,
                    gamma,
                )
                rgba = np.repeat(gray[:, :, None], 4, axis=2)
                rgba[:, :, 3] = 255
                image = Image.fromarray(_apply_alpha(rgba, mask), "RGBA")
            output = BytesIO()
            image.save(output, format="PNG")
            _write_cached_tile(cache_path, output.getvalue())
            return Response(
                content=output.getvalue(),
                media_type="image/png",
            )
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(
            status_code=503,
            detail="rio-tiler is not installed",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Unable to render tile: {exc}",
        ) from exc


@router.get("/{image_id}/{z}/{x}/{y}.png")
def get_tile(image_id: str, z: int, x: int, y: int) -> Response:
    composite = repository.get_composite(image_id)
    if composite and composite.get("path"):
        raster_path = Path(composite["path"])
    else:
        scene = repository.get_scene(image_id)
        if scene is None:
            raise HTTPException(status_code=404, detail="Image not found")
        raster_path = (
            settings.raw_data_dir
            / "satellite"
            / "sentinel-2"
            / scene["acquired_date"]
            / f"{scene['provider_item_id']}-B04.tif"
        )
    if not raster_path.is_file():
        raise HTTPException(status_code=404, detail="Raster is not prepared or downloaded")

    cache_path = _tile_cache_path(f"{image_id}|{z}|{x}|{y}")
    cached = _read_cached_tile(cache_path)
    if cached is not None:
        return Response(content=cached, media_type="image/png")

    try:
        from rio_tiler.errors import TileOutsideBounds
        from rio_tiler.io import COGReader

        with COGReader(str(raster_path)) as cog:
            try:
                tile, mask = cog.tile(x, y, z)
            except TileOutsideBounds as exc:
                raise HTTPException(status_code=404, detail="Tile outside raster bounds") from exc
            bands = tile.transpose(1, 2, 0)
            if bands.shape[2] >= 3:
                rgb = bands[:, :, :3]
            else:
                rgb = bands[:, :, 0:1]
            if np.issubdtype(rgb.dtype, np.floating):
                rgb = np.clip(rgb * 255, 0, 255).astype("uint8")
            elif rgb.dtype != np.uint8:
                rgb = np.clip(rgb / 4, 0, 255).astype("uint8")
            if mask is not None:
                alpha = mask
                rgb = rgb if rgb.shape[2] == 3 else np.repeat(rgb, 3, axis=2)
                image = Image.fromarray(rgb, "RGB").convert("RGBA")
                image.putalpha(Image.fromarray(alpha))
            else:
                rgb = rgb if rgb.shape[2] == 3 else np.repeat(rgb, 3, axis=2)
                image = Image.fromarray(rgb, "RGB")
            from io import BytesIO

            output = BytesIO()
            image.save(output, format="PNG")
            _write_cached_tile(cache_path, output.getvalue())
            return Response(content=output.getvalue(), media_type="image/png")
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="rio-tiler is not installed") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unable to render tile: {exc}") from exc
