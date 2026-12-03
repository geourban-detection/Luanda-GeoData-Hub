from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.auth.passwords import hash_password
from app.auth.repository import AuthRepository
from app.core.config import Settings
from app.main import app, settings


def test_production_settings_require_api_token() -> None:
    with pytest.raises(ValidationError, match="API_AUTH_TOKEN is required"):
        Settings(_env_file=None, app_env="production")


def test_individual_authentication_can_be_selected_for_production() -> None:
    config = Settings(
        _env_file=None,
        app_env="production",
        auth_mode="individual",
    )

    assert config.auth_mode == "individual"


def test_individual_authentication_rejects_legacy_static_token() -> None:
    with pytest.raises(ValidationError, match="must not be set when AUTH_MODE=individual"):
        Settings(
            _env_file=None,
            app_env="production",
            auth_mode="individual",
            api_auth_token="legacy-static-token",
        )


def test_api_token_protects_data_routes_and_leaves_health_available(monkeypatch) -> None:
    monkeypatch.setattr(settings, "api_auth_token", SecretStr("test-secret-token"))
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/satellite/products").status_code == 401
    assert client.get(
        "/api/v1/satellite/products",
        headers={"Authorization": "Bearer test-secret-token"},
    ).status_code == 200


def test_individual_login_me_and_logout_lifecycle(monkeypatch, tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    user = repository.create_user(
        "individual.user",
        hash_password("a-long-test-password"),
    )
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository)
    client = TestClient(app)
    try:
        assert client.get("/api/v1/auth/me").status_code == 401
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "INDIVIDUAL.USER", "password": "a-long-test-password"},
        )
        assert response.status_code == 200
        token = response.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        profile = client.get("/api/v1/auth/me", headers=headers)
        assert profile.status_code == 200
        assert profile.json()["username"] == user["username"]
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    finally:
        repository.close()


def test_individual_login_rejects_invalid_credentials(monkeypatch, tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository)
    client = TestClient(app)
    try:
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "unknown.user", "password": "a-long-test-password"},
        )
        assert response.status_code == 401
        assert response.json()["error"]["message"] == "Invalid username or password"
        invalid_password = "tiny"
        response = client.post(
            "/api/v1/auth/login",
            json={"username": "unknown.user", "password": invalid_password},
        )
        assert response.status_code == 422
        assert invalid_password not in response.text
    finally:
        repository.close()


def test_individual_roles_enforce_read_only_and_operator_access(monkeypatch, tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    users = {
        role: repository.create_user(
            f"{role}.user",
            hash_password(f"{role}-test-password"),
            role=role,
        )
        for role in ("admin", "operator", "viewer")
    }
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository)
    client = TestClient(app)
    try:
        tokens = {}
        for role in users:
            response = client.post(
                "/api/v1/auth/login",
                json={
                    "username": f"{role}.user",
                    "password": f"{role}-test-password",
                },
            )
            assert response.status_code == 200
            tokens[role] = response.json()["access_token"]

        viewer_headers = {"Authorization": f"Bearer {tokens['viewer']}"}
        operator_headers = {"Authorization": f"Bearer {tokens['operator']}"}
        admin_headers = {"Authorization": f"Bearer {tokens['admin']}"}
        assert client.get("/api/v1/auth/me", headers=viewer_headers).json()["role"] == "viewer"
        assert client.post(
            "/api/imagery/composites",
            json={},
            headers=viewer_headers,
        ).status_code == 403
        assert client.get(
            "/api/v1/satellite/search?start=2024-01-01&end=2024-01-02",
            headers=viewer_headers,
        ).status_code == 403
        assert client.post(
            "/api/imagery/composites",
            json={},
            headers=operator_headers,
        ).status_code == 422
        assert client.post(
            "/api/imagery/composites",
            json={},
            headers=admin_headers,
        ).status_code == 422
        assert client.post("/api/v1/auth/logout", headers=viewer_headers).status_code == 204
    finally:
        repository.close()


def test_production_settings_reject_private_external_urls() -> None:
    with pytest.raises(ValidationError, match="must not target localhost"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="strong-token",
            earth_search_url="http://127.0.0.1:8080",
        )


def test_production_settings_reject_http_external_urls() -> None:
    with pytest.raises(ValidationError, match="must use HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="strong-token",
            earth_search_url="http://earth-search.example.test",
        )
