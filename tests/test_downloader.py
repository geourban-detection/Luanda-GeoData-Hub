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
    SESSION,
    download_scene_assets,
    required_assets_for_operation,
    validate_scene_assets,
)
from app.catalog.repository import CatalogRepository


class DownloadResponse:
    def __init__(
        self,
        content: bytes,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
    ):
        self.content = content
        self.status_code = status_code
        self.headers = headers or {"Content-Length": str(len(content))}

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


@pytest.fixture(autouse=True)
def allow_mock_asset_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "app.acquisition.network.socket.getaddrinfo",
        lambda hostname, port, **kwargs: [
            (2, 1, 6, "", ("8.8.8.8", port))
        ],
    )


def test_required_assets_are_selected_by_operation() -> None:
    assert required_assets_for_operation("rgb") == ("B02", "B03", "B04", "SCL")
    assert required_assets_for_operation("ndvi") == ("B04", "B08", "SCL")
    assert required_assets_for_operation("ndbi") == ("B08", "B11", "SCL")
    assert required_assets_for_operation("standard") == REQUIRED_ASSETS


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


def test_download_rejects_private_asset_url_before_request(
    tmp_path: Path,
) -> None:
    scene = sample_scene()
    scene["assets"]["B02"] = "https://127.0.0.1/private.tif"
    with patch("app.acquisition.downloader.SESSION.get") as get:
        with pytest.raises(ValueError, match="non-public"):
            download_scene_assets(scene, tmp_path)
    get.assert_not_called()


def test_download_rejects_plain_http_asset_url(tmp_path: Path) -> None:
    scene = sample_scene()
    scene["assets"]["B02"] = "http://assets.example.test/B02.tif"
    with patch("app.acquisition.downloader.SESSION.get") as get:
        with pytest.raises(ValueError, match="HTTPS"):
            download_scene_assets(scene, tmp_path)
    get.assert_not_called()


def test_redirect_target_is_revalidated_and_redirects_are_manual() -> None:
    from app.acquisition.network import get_remote_response

    responses = [
        DownloadResponse(b"", 302, {"Location": "https://cdn.example.test/B02.tif"}),
        DownloadResponse(b"asset"),
    ]
    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=responses,
    ) as get:
        response = get_remote_response(
            SESSION,
            "https://source.example.test/B02.tif",
            timeout=(10, 300),
            stream=True,
        )

    assert response.content == b"asset"
    assert get.call_count == 2
    assert all(call.kwargs["allow_redirects"] is False for call in get.call_args_list)


def test_redirect_to_private_address_is_blocked() -> None:
    from app.acquisition.network import get_remote_response

    with patch(
        "app.acquisition.downloader.SESSION.get",
        return_value=DownloadResponse(
            b"",
            302,
            {"Location": "https://127.0.0.1/internal"},
        ),
    ) as get:
        with pytest.raises(ValueError, match="non-public"):
            get_remote_response(
                SESSION,
                "https://source.example.test/B02.tif",
                timeout=(10, 300),
                stream=True,
            )
    get.assert_called_once()


def test_hostname_resolution_rejects_any_nonpublic_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import socket

    from app.acquisition.network import validate_remote_asset_url

    monkeypatch.setattr(
        "app.acquisition.network.socket.getaddrinfo",
        lambda hostname, port, **kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", port)),
        ],
    )

    with pytest.raises(ValueError, match="non-public"):
        validate_remote_asset_url("https://mixed.example.test/B02.tif")


def test_https_adapter_pins_public_ip_and_preserves_tls_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import requests

    from app.acquisition.network import PinnedHTTPSAdapter

    monkeypatch.setattr(
        "app.acquisition.network.resolve_public_addresses",
        lambda hostname, port=443: ["93.184.216.34"],
    )
    adapter = PinnedHTTPSAdapter()
    request = requests.Request(
        "GET",
        "https://assets.example.test/object.tif",
    ).prepare()

    pool = adapter.get_connection_with_tls_context(request, True)

    assert pool.host == "93.184.216.34"
    assert pool.conn_kw["server_hostname"] == "assets.example.test"
    assert pool.assert_hostname == "assets.example.test"
    adapter.close()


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


def test_ndbi_download_accepts_native_20m_b11(tmp_path: Path) -> None:
    scene = sample_scene()
    scene["assets"]["B11"] = "https://example.test/B11.tif"
    payloads = {
        "B08": raster_bytes(10),
        "B11": raster_bytes(20),
        "SCL": raster_bytes(20),
    }
    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=lambda url, **kwargs: DownloadResponse(
            payloads[url.rsplit("/", 1)[-1].removesuffix(".tif")]
        ),
    ):
        downloads, _ = download_scene_assets(
            scene,
            tmp_path,
            required_assets_for_operation("ndbi"),
        )

    assert set(downloads) == {"B08", "B11", "SCL"}


def test_ndbi_download_rejects_resampled_10m_b11(tmp_path: Path) -> None:
    scene = sample_scene()
    scene["assets"]["B11"] = "https://example.test/B11.tif"
    payloads = {
        "B08": raster_bytes(10),
        "B11": raster_bytes(10),
        "SCL": raster_bytes(20),
    }
    with patch(
        "app.acquisition.downloader.SESSION.get",
        side_effect=lambda url, **kwargs: DownloadResponse(
            payloads[url.rsplit("/", 1)[-1].removesuffix(".tif")]
        ),
    ):
        with pytest.raises(ValueError, match="B11: expected 20 m"):
            download_scene_assets(
                scene,
                tmp_path,
                required_assets_for_operation("ndbi"),
            )

    assert not (tmp_path / "manifest.json").exists()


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
