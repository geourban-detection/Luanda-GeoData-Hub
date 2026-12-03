from __future__ import annotations

import json
import time
import unittest
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
import rasterio
from PIL import Image
from rasterio.transform import from_origin

from app.api.routes import tiles
from app.api.routes.tiles import (
    REFLECTANCE_BANDS,
    SCL_PALETTE,
    VISUALIZATION_SCENE_IDS,
    _compose_rgb_tile,
    _read_cached_tile,
    _reflectance_to_display,
    _render_scl,
    _sampled_reflectance_values,
    _scene_band_calibration,
    _shared_reflectance_stretches,
    _transparent_tile_response,
)


class TileRenderingTests(unittest.TestCase):
    def tearDown(self) -> None:
        tiles._REFLECTANCE_STRETCH_CACHE = None
        tiles._SCENE_STRETCH_CACHE.clear()

    def test_reflectance_stretch_clips_and_maps_shared_limits(self) -> None:
        values = np.array([[1000, 2500, 4000]], dtype=np.uint16)

        rendered = _reflectance_to_display(
            values,
            0.0001,
            -0.1,
            (0.05, 0.25),
        )

        np.testing.assert_array_equal(rendered, [[0, 128, 255]])

    def test_display_adjustments_apply_contrast_brightness_and_gamma(self) -> None:
        values = np.array([[2000]], dtype=np.uint16)

        default = _reflectance_to_display(values, 0.0001, -0.1, (0, 0.2))
        brighter_gamma = _reflectance_to_display(
            values,
            0.0001,
            -0.1,
            (0, 0.2),
            gamma=200,
        )
        brighter_offset = _reflectance_to_display(
            values,
            0.0001,
            -0.1,
            (0, 0.2),
            brightness=10,
        )

        self.assertEqual(default[0, 0], 128)
        self.assertGreater(brighter_gamma[0, 0], default[0, 0])
        self.assertGreater(brighter_offset[0, 0], default[0, 0])

    def test_rgb_channel_order_is_red_green_blue(self) -> None:
        bands = {
            "B04": np.array([[2000]], dtype=np.uint16),
            "B03": np.array([[3000]], dtype=np.uint16),
            "B02": np.array([[4000]], dtype=np.uint16),
        }
        calibration = {band: (0.0001, -0.1) for band in bands}

        rendered = _compose_rgb_tile(
            bands,
            calibration,
            (0, 0.3),
        )

        np.testing.assert_array_equal(rendered, [[[85, 170, 255]]])

    def test_scene_calibration_uses_saved_band_metadata(self) -> None:
        with TemporaryDirectory() as directory:
            metadata = {
                "bands": {
                    "B04": {
                        "quantification_value": 0.0001,
                        "boa_add_offset": -0.1,
                    }
                }
            }
            Path(directory, "metadata.json").write_text(
                json.dumps(metadata),
                encoding="utf-8",
            )

            calibration = _scene_band_calibration(
                {"id": VISUALIZATION_SCENE_IDS[0], "local_directory": directory},
                "B04",
            )

        self.assertEqual(calibration, (0.0001, -0.1))

    def test_reflectance_cog_is_not_calibrated_twice(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = {
                "bands": {
                    "B04": {
                        "quantification_value": 10000,
                        "boa_add_offset": -1000,
                    }
                }
            }
            (root / "metadata.json").write_text(
                json.dumps(metadata),
                encoding="utf-8",
            )
            reflectance_path = root / "B04_reflectance.tif"
            reflectance_path.touch()
            scene = {
                "id": VISUALIZATION_SCENE_IDS[0],
                "local_directory": directory,
                "products": {"cogs": {"B04": str(reflectance_path)}},
            }

            calibration = _scene_band_calibration(scene, "B04")

        self.assertEqual(calibration, (1.0, 0.0))

    def test_planetary_computer_uses_verified_product_xml_calibration(self) -> None:
        calibration = _scene_band_calibration(
            {
                "id": (
                    "S2A_MSIL2A_20220609T090601_R050_T33LUL_20240619T205636"
                )
            },
            "B04",
        )

        self.assertEqual(calibration, (0.0001, -0.1))

    def test_display_statistics_exclude_nodata_pixels(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = {
                "bands": {
                    "B04": {
                        "quantification_value": 0.0001,
                        "boa_add_offset": -0.1,
                    }
                }
            }
            (root / "metadata.json").write_text(
                json.dumps(metadata),
                encoding="utf-8",
            )
            raster_path = root / "B04.tif"
            with rasterio.open(
                raster_path,
                "w",
                driver="GTiff",
                width=2,
                height=2,
                count=1,
                dtype="uint16",
                nodata=0,
                crs="EPSG:32733",
                transform=from_origin(0, 20, 10, 10),
            ) as dataset:
                dataset.write(
                    np.array([[0, 1000], [2000, 3000]], dtype=np.uint16),
                    1,
                )

            samples = _sampled_reflectance_values(
                {
                    "id": VISUALIZATION_SCENE_IDS[0],
                    "local_directory": directory,
                    "assets": {"B04": str(raster_path)},
                },
                "B04",
            )

        self.assertEqual(samples.size, 3)
        np.testing.assert_allclose(
            np.sort(samples),
            [0, 0.1, 0.2],
            atol=1e-7,
        )

    def test_display_statistics_exclude_nan_nodata_in_reflectance_cogs(self) -> None:
        with TemporaryDirectory() as directory:
            raster_path = Path(directory) / "B04_reflectance.tif"
            with rasterio.open(
                raster_path,
                "w",
                driver="GTiff",
                width=2,
                height=2,
                count=1,
                dtype="float32",
                nodata=np.nan,
                crs="EPSG:32733",
                transform=from_origin(0, 20, 10, 10),
            ) as dataset:
                dataset.write(
                    np.array([[np.nan, 0.1], [0.2, 0.3]], dtype=np.float32),
                    1,
                )
            scene = {
                "id": VISUALIZATION_SCENE_IDS[0],
                "products": {"cogs": {"B04": str(raster_path)}},
            }

            samples = _sampled_reflectance_values(scene, "B04")

        self.assertEqual(samples.size, 3)
        self.assertTrue(np.isfinite(samples).all())
        np.testing.assert_allclose(np.sort(samples), [0.1, 0.2, 0.3], atol=1e-7)

    def test_missing_calibration_uses_raw_values_for_visual_display_only(self) -> None:
        self.assertEqual(
            _scene_band_calibration({"id": "unverified-scene"}, "B04"),
            (1.0, 0.0),
        )

    def test_shared_ranges_pool_samples_from_both_scenes(self) -> None:
        scene_by_id = {scene_id: {"id": scene_id} for scene_id in VISUALIZATION_SCENE_IDS}

        def sample(scene: dict, band: str) -> np.ndarray:
            scene_index = VISUALIZATION_SCENE_IDS.index(scene["id"])
            band_index = REFLECTANCE_BANDS.index(band)
            base = 0.1 * (band_index + 1) + scene_index * 0.02
            return np.array([base, base + 0.01], dtype=np.float32)

        with (
            patch(
                "app.api.routes.tiles.repository.get_scene",
                side_effect=scene_by_id.get,
            ),
            patch(
                "app.api.routes.tiles._sampled_reflectance_values",
                side_effect=sample,
            ),
        ):
            rgb_range, band_ranges = _shared_reflectance_stretches()

        expected_rgb = np.percentile(
            np.concatenate(
                [
                    sample(scene_by_id[scene_id], band)
                    for scene_id in VISUALIZATION_SCENE_IDS
                    for band in ("B04", "B03", "B02")
                ]
            ),
            [2, 98],
        )
        expected_b04 = np.percentile(
            np.concatenate(
                [
                    sample(scene_by_id[scene_id], "B04")
                    for scene_id in VISUALIZATION_SCENE_IDS
                ]
            ),
            [2, 98],
        )

        np.testing.assert_allclose(rgb_range, expected_rgb)
        np.testing.assert_allclose(band_ranges["B04"], expected_b04)

    def test_scl_classes_are_categorical_and_nodata_is_transparent(self) -> None:
        values = np.array([[0, 4, 6, 9]], dtype=np.uint8)

        rendered = np.asarray(_render_scl(values, None))

        self.assertEqual(rendered[0, 0, 3], 0)
        np.testing.assert_array_equal(rendered[0, 1], SCL_PALETTE[4])
        np.testing.assert_array_equal(rendered[0, 2], SCL_PALETTE[6])
        np.testing.assert_array_equal(rendered[0, 3], SCL_PALETTE[9])

    def test_outside_coverage_tile_is_transparent_png(self) -> None:
        response = _transparent_tile_response()
        image = Image.open(BytesIO(response.body)).convert("RGBA")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.media_type, "image/png")
        self.assertEqual(image.size, (256, 256))
        self.assertEqual(image.getchannel("A").getbbox(), None)

    def test_tile_cache_expires_stale_entries(self) -> None:
        with TemporaryDirectory() as directory:
            cache_path = Path(directory) / "tile.png"
            cache_path.write_bytes(b"tile")
            cache_path.touch()
            stale_time = time.time() - tiles.TILE_CACHE_TTL_SECONDS - 1
            import os
            os.utime(cache_path, (stale_time, stale_time))

            self.assertIsNone(_read_cached_tile(cache_path))
            self.assertFalse(cache_path.exists())


if __name__ == "__main__":
    unittest.main()
