import logging
from uuid import UUID

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_liveness_endpoint() -> None:
    response = client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_request_id_is_returned_and_logged(caplog) -> None:
    with caplog.at_level(logging.INFO, logger="geodata.api"):
        response = client.get("/health/live")

    request_id = response.headers["X-Request-ID"]
    UUID(request_id)
    assert f"request_id={request_id}" in caplog.text


def test_readiness_reports_missing_catalog(tmp_path, monkeypatch) -> None:
    from app.api.routes import health

    monkeypatch.setattr(
        health.settings,
        "data_dir",
        tmp_path,
    )
    monkeypatch.setattr(
        health.settings,
        "catalog_data_dir",
        tmp_path,
    )
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not-ready"
