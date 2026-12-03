from __future__ import annotations

import numpy as np
import pytest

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

    quality = masks["quality_mask"]
    assert quality[0, 0] == 0
    assert quality[0, 1] == 1
    assert quality[0, 2] == 5
    assert quality[0, 3] == 3
    assert quality[1, 0] == 4
    assert quality[1, 2] == 2
    assert quality[1, 3] == 2
    assert quality[2, 0] == 2
    assert quality[2, 1] == 1
    assert quality[2, 2] == 6
    assert quality[2, 3] == 6


def test_scl_masks_reject_invalid_classes_and_rejects_values_outside_range() -> None:
    policy = SCLQualityPolicy(
        reject_unclassified=True,
        reject_defective=True,
        reject_snow=True,
    )
    scl = np.arange(12, dtype=np.uint8).reshape(3, 4)
    masks = scl_masks(scl, policy)

    assert masks["quality_mask"].shape == scl.shape
    assert masks["invalid_pixel_mask"][0, 0] == 1
    assert masks["defective_mask"][0, 1] == 1
    assert masks["snow_mask"][2, 3] == 1
    assert masks["quality_mask"][2, 3] == 1

    with pytest.raises(ValueError, match="0-11"):
        scl_masks(np.array([[12]], dtype=np.uint8), policy)
    with pytest.raises(ValueError, match="0-11"):
        scl_masks(np.array([[256]], dtype=np.uint16), policy)
    with pytest.raises(ValueError, match="0-11"):
        scl_masks(np.array([[4.5]], dtype=np.float32), policy)
