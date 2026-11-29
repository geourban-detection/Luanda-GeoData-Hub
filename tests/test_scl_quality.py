from __future__ import annotations

import numpy as np

from app.processing.scl_quality import SCLQualityPolicy, scl_masks


def test_scl_masks_preserve_water_and_separate_cloud_shadow_classes() -> None:
    scl = np.array([[0, 1, 2, 3], [6, 7, 8, 9], [10, 11, 4, 5]], dtype=np.uint8)
    masks = scl_masks(scl, SCLQualityPolicy())

    assert masks["valid_data_mask"][0, 0] == 0
    assert masks["invalid_pixel_mask"][0, 1] == 1
    assert masks["uncertain_pixel_mask"][0, 2] == 1
    assert masks["cloud_shadow_mask"][0, 3] == 1
    assert masks["cloud_mask"][1, 2] == 1
    assert masks["cloud_mask"][1, 3] == 1
    assert masks["cloud_mask"][2, 0] == 1
    assert masks["water_mask"][1, 0] == 1
    assert masks["invalid_pixel_mask"][1, 0] == 0
