from unittest.mock import Mock, patch

import pytest
import requests

from app.providers.earth_search import get_feature, normalize_feature


def test_earth_search_normalization() -> None:
    feature = {
        "id": "S2A_TEST",
        "collection": "sentinel-2-c1-l2a",
        "bbox": [13.0, -9.0, 13.5, -8.5],
        "properties": {
            "datetime": "2026-08-22T09:30:00Z",
            "eo:cloud_cover": "12.5",
            "proj:epsg": 32733,
        },
        "assets": {
            "B02": {"href": "https://example.test/B02.tif"},
            "B11": {"href": "https://example.test/B11.tif"},
            "SCL": {"href": "https://example.test/SCL.tif"},
        },
    }

    scene = normalize_feature(feature)

    assert scene["id"] == "earth-search:S2A_TEST"
    assert scene["acquired_date"] == "2026-08-22"
    assert scene["cloud_cover"] == 12.5
    assert scene["assets"]["SCL"].endswith("SCL.tif")
    assert scene["assets"]["B11"].endswith("B11.tif")


def test_provider_item_redirects_are_not_followed() -> None:
    response = Mock(status_code=302)
    with patch(
        "app.providers.earth_search.SESSION.get",
        return_value=response,
    ) as get:
        with pytest.raises(requests.RequestException, match="redirects"):
            get_feature("S2A_TEST")

    assert get.call_args.kwargs["allow_redirects"] is False
    response.close.assert_called_once()
