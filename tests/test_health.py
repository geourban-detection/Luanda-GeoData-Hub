from fastapi.testclient import TestClient
from pydantic import SecretStr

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


def test_metrics_endpoint_exposes_request_metrics() -> None:
    client.get("/health/live")
    response = client.get("/metrics")

    assert response.status_code == 200
    assert b"geodata_http_requests_total" in response.content


def test_metrics_endpoint_can_use_a_dedicated_bearer_token(monkeypatch) -> None:
    from app.main import settings

    monkeypatch.setattr(settings, "prometheus_token", SecretStr("metrics-secret"))

    assert client.get("/metrics").status_code == 401
    response = client.get(
        "/metrics",
        headers={"Authorization": "Bearer metrics-secret"},
    )
    assert response.status_code == 200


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
