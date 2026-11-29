import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

import app.api.routes.acquisitions as acquisitions
from app.acquisition.downloader import (
    REQUIRED_ASSETS,
    download_scene_assets,
    validate_scene_assets,
)
from app.catalog.repository import CatalogRepository


class DownloadResponse:
    def __init__(self, content: bytes):
        self.content = content
        self.headers = {"Content-Length": str(len(content))}

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, chunk_size: int):
        yield self.content

    def close(self) -> None:
        return None


def raster_bytes(resolution: int) -> bytes:
    with MemoryFile() as memory_file:
        with memory_file.open(
            driver="GTiff",
            width=4,
            height=4,
            count=1,
            dtype="uint16",
            crs="EPSG:32733",
            transform=from_origin(300000, 9000000, resolution, resolution),
        ) as dataset:
            dataset.write(np.ones((1, 4, 4), dtype="uint16"))
        return memory_file.read()


def sample_scene() -> dict:
    return {
        "id": "earth-search:S2A_TEST",
        "provider_item_id": "S2A_TEST",
        "acquired_at": "2021-05-25T09:00:00Z",
        "assets": {band: f"https://example.test/{band}.tif" for band in REQUIRED_ASSETS},
    }


def test_download_requires_every_spectral_asset(tmp_path: Path) -> None:
    scene = sample_scene()
    scene["assets"].pop("SCL")

    with patch("app.acquisition.downloader.SESSION.get") as get:
        with pytest.raises(ValueError, match="SCL"):
            download_scene_assets(scene, tmp_path)

    get.assert_not_called()
    assert not (tmp_path / "manifest.json").exists()


def test_download_validates_all_assets_and_records_hashes(tmp_path: Path) -> None:
    scene = sample_scene()
    payloads = {
        band: raster_bytes(20 if band == "SCL" else 10)
        for band in REQUIRED_ASSETS
    }
    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=lambda url, **kwargs: DownloadResponse(
            payloads[url.rsplit("/", 1)[-1].removesuffix(".tif")]
        ),
    ):
        downloads, checksums = download_scene_assets(scene, tmp_path)

    assert set(downloads) == set(REQUIRED_ASSETS)
    validation = validate_scene_assets(downloads)
    assert set(validation) == set(REQUIRED_ASSETS)
    for band in REQUIRED_ASSETS:
        assert Path(downloads[band]).is_file()
        assert checksums[band] == hashlib.sha256(
            Path(downloads[band]).read_bytes()
        ).hexdigest()

    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["assets"]) == set(REQUIRED_ASSETS)
    assert manifest["sha256"] == checksums
    assert set(manifest["validation"]) == set(REQUIRED_ASSETS)


def test_download_does_not_replace_existing_files(tmp_path: Path) -> None:
    scene = sample_scene()
    existing_path = tmp_path / "S2A_TEST-B02.tif"
    original = raster_bytes(10)
    existing_path.write_bytes(original)
    payloads = {
        band: raster_bytes(20 if band == "SCL" else 10)
        for band in REQUIRED_ASSETS
    }

    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=lambda url, **kwargs: DownloadResponse(
            payloads[url.rsplit("/", 1)[-1].removesuffix(".tif")]
        ),
    ):
        download_scene_assets(scene, tmp_path)

    assert existing_path.read_bytes() == original


def test_download_rejects_invalid_raster_data(tmp_path: Path) -> None:
    scene = sample_scene()
    payloads = {
        band: raster_bytes(20 if band == "SCL" else 10)
        for band in REQUIRED_ASSETS
    }
    payloads["B04"] = b"not a GeoTIFF"

    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=lambda url, **kwargs: DownloadResponse(
            payloads[url.rsplit("/", 1)[-1].removesuffix(".tif")]
        ),
    ):
        with pytest.raises(ValueError, match="B04"):
            download_scene_assets(scene, tmp_path)

    assert not (tmp_path / "manifest.json").exists()
    assert not list(tmp_path.glob("*.part"))


def test_acquisition_stays_failed_if_required_assets_are_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = CatalogRepository(tmp_path / "catalog.sqlite3")
    repository.upsert_scenes(
        [
            {
                "id": "earth-search:S2A_TEST",
                "source": "earth-search",
                "provider_item_id": "S2A_TEST",
                "acquired_at": "2021-05-25T09:00:00Z",
                "acquired_date": "2021-05-25",
                "assets": {},
            }
        ]
    )
    acquisition = repository.create_acquisition(
        "earth-search:S2A_TEST",
        "earth-search",
    )
    monkeypatch.setattr(acquisitions, "repository", repository)
    monkeypatch.setattr(
        acquisitions,
        "settings",
        SimpleNamespace(raw_data_dir=tmp_path),
    )
    monkeypatch.setattr(
        acquisitions,
        "download_scene_assets",
        lambda *_: ({"B02": str(tmp_path / "B02.tif")}, {"B02": "hash"}),
    )

    acquisitions.run_acquisition(acquisition["id"], "earth-search:S2A_TEST")

    result = repository.get_acquisition(acquisition["id"])
    assert result is not None
    assert result["status"] == "failed"
    assert "B03" in result["error"]
    scene = repository.get_scene("earth-search:S2A_TEST")
    assert scene is not None
    assert scene["products"]["original"] == {}
