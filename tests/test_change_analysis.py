from __future__ import annotations

from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from app.api.routes import analysis as analysis_routes
from app.catalog.repository import CatalogRepository
from app.main import app
from app.processing.change_analysis import calculate_index


def test_calculate_ndvi_and_mask_zero_denominator() -> None:
    result = calculate_index(
        "ndvi",
        {
            "B08": np.array([0.8, 0.2, 0.0], dtype=np.float32),
            "B04": np.array([0.2, 0.2, 0.0], dtype=np.float32),
        },
    )

    np.testing.assert_allclose(result[:2], [0.6, 0.0])
    assert np.isnan(result[2])


def test_calculate_ndbi_uses_swir_and_nir_bands() -> None:
    result = calculate_index(
        "ndbi",
        {
            "B11": np.array([0.8, 0.2, 0.0], dtype=np.float32),
            "B08": np.array([0.2, 0.2, 0.0], dtype=np.float32),
        },
    )

    np.testing.assert_allclose(result[:2], [0.6, 0.0])
    assert np.isnan(result[2])


def test_analysis_request_is_queued_and_exposed_without_local_paths(
    tmp_path: Path, monkeypatch
) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    monkeypatch.setattr(analysis_routes, "repository", repository)
    scenes = []
    for scene_id, acquired_date in (
        ("scene-2020", "2020-01-01"),
        ("scene-2021", "2021-01-01"),
    ):
        bands = {}
        for band in ("B08", "B04"):
            path = tmp_path / f"{scene_id}-{band}.tif"
            path.touch()
            bands[band] = {"path": str(path)}
        quality_path = tmp_path / f"{scene_id}-quality.tif"
        quality_path.touch()
        scenes.append(
            {
                "id": scene_id,
                "source": "test",
                "acquired_date": acquired_date,
                "acquired_at": f"{acquired_date}T00:00:00Z",
                "harmonization": {
                    "status": "completed",
                    "bands": bands,
                    "quality_mask": {"path": str(quality_path)},
                },
            }
        )
    repository.upsert_scenes(scenes)

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/analysis/changes",
            json={
                "earlier_scene_id": "scene-2020",
                "later_scene_id": "scene-2021",
                "index": "ndvi",
            },
        )

    assert response.status_code == 202
    record = response.json()
    assert response.headers["location"].endswith(f"/api/v1/analysis/changes/{record['id']}")
    assert record["status"] == "pending"
    assert "status_href" in record
    assert "result" not in record
    stored = repository.get_analysis(record["id"])
    assert stored is not None
    assert stored["status"] == "pending"


def test_analysis_rejects_same_or_reverse_date_scenes(tmp_path: Path, monkeypatch) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    monkeypatch.setattr(analysis_routes, "repository", repository)
    repository.upsert_scenes(
        [
            {"id": "scene-a", "source": "test", "acquired_date": "2022-01-01"},
            {"id": "scene-b", "source": "test", "acquired_date": "2021-01-01"},
        ]
    )

    with TestClient(app) as client:
        same = client.post(
            "/api/v1/analysis/changes",
            json={
                "earlier_scene_id": "scene-a",
                "later_scene_id": "scene-a",
                "index": "ndvi",
            },
        )
        reverse = client.post(
            "/api/v1/analysis/changes",
            json={
                "earlier_scene_id": "scene-a",
                "later_scene_id": "scene-b",
                "index": "ndvi",
            },
        )

    assert same.status_code == 422
    assert reverse.status_code == 409

