from __future__ import annotations

from pathlib import Path
from io import BytesIO

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image

from app.api.routes.catalog import repository
from app.core.config import get_settings

router = APIRouter(prefix="/api/tiles", tags=["tiles"])
settings = get_settings()
TILE_CACHE_DIR = settings.cache_data_dir / "tiles"
TILE_CACHE_DIR.mkdir(parents=True, exist_ok=True)


@router.get("/{scene_id}/{band}/{z}/{x}/{y}.png")
def get_scene_band_tile(
    scene_id: str,
    band: str,
    z: int,
    x: int,
    y: int,
) -> Response:
    scene = repository.get_scene(scene_id)
    if scene is None:
        raise HTTPException(status_code=404, detail="Scene not found")
    band = band.upper()
    raster_path = Path((scene.get("assets") or {}).get(band, ""))
    if not raster_path.is_file():
        raise HTTPException(status_code=404, detail="Local band not available")
    cache_path = (
        TILE_CACHE_DIR
        / f"{scene_id}-{band}-{z}-{x}-{y}.png"
    )
    if cache_path.is_file():
        return Response(
            content=cache_path.read_bytes(),
            media_type="image/png",
        )
    try:
        from rio_tiler.errors import TileOutsideBounds
        from rio_tiler.io import COGReader

        with COGReader(str(raster_path)) as cog:
            try:
                tile, mask = cog.tile(x, y, z)
            except TileOutsideBounds as exc:
                raise HTTPException(
                    status_code=404,
                    detail="Tile outside raster bounds",
                ) from exc
            data = tile.transpose(1, 2, 0)
            if data.shape[2] >= 3:
                gray = data[:, :, 0]
            else:
                gray = data[:, :, 0]
            if gray.dtype != np.uint8:
                gray = np.clip(gray / 4, 0, 255).astype("uint8")
            image = Image.fromarray(gray, "L").convert("RGBA")
            if mask is not None:
                image.putalpha(Image.fromarray(mask))
            output = BytesIO()
            image.save(output, format="PNG")
            cache_path.write_bytes(output.getvalue())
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

    cache_path = TILE_CACHE_DIR / f"{image_id}-{z}-{x}-{y}.png"
    if cache_path.is_file():
        return Response(content=cache_path.read_bytes(), media_type="image/png")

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
            if rgb.dtype != np.uint8:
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
            cache_path.write_bytes(output.getvalue())
            return Response(content=output.getvalue(), media_type="image/png")
    except HTTPException:
        raise
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="rio-tiler is not installed") from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unable to render tile: {exc}") from exc
