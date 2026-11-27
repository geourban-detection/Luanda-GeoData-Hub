from app.providers.earth_search import normalize_feature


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
            "SCL": {"href": "https://example.test/SCL.tif"},
        },
    }

    scene = normalize_feature(feature)

    assert scene["id"] == "earth-search:S2A_TEST"
    assert scene["acquired_date"] == "2026-08-22"
    assert scene["cloud_cover"] == 12.5
    assert scene["assets"]["SCL"].endswith("SCL.tif")
