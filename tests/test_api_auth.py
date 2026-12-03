from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.main import app, settings


def test_production_settings_require_api_token() -> None:
    with pytest.raises(ValidationError, match="API_AUTH_TOKEN is required"):
        Settings(_env_file=None, app_env="production")


def test_api_token_protects_data_routes_and_leaves_health_available(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_token", SecretStr("test-secret-token"))
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/satellite/products").status_code == 401
    assert client.get(
        "/api/v1/satellite/products",
        headers={"Authorization": "Bearer test-secret-token"},
    ).status_code == 200
