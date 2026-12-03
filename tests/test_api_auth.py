from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

import app.main as main_module
from app.auth.passwords import hash_password
from app.auth.repository import AuthRepository
from app.core.config import Settings
from app.main import app, settings
from app.security.crypto import FieldCipher, KeyRing, write_keyring


def _repository(database_path) -> AuthRepository:
    return AuthRepository(
        f"sqlite:///{database_path}",
        FieldCipher(KeyRing.generate()),
    )


def test_production_settings_require_api_token() -> None:
    with pytest.raises(ValidationError, match="API_AUTH_TOKEN is required"):
        Settings(_env_file=None, app_env="production")


def test_individual_authentication_can_be_selected_for_production(tmp_path) -> None:
    keyring_path = tmp_path / "keyring.json"
    write_keyring(keyring_path, KeyRing.generate())
    certificate_path = tmp_path / "server.crt"
    private_key_path = tmp_path / "server.key"
    certificate_path.write_text("test certificate", encoding="utf-8")
    private_key_path.write_text("test private key", encoding="utf-8")
    config = Settings(
        _env_file=None,
        app_env="production",
        auth_mode="individual",
        field_encryption_key_file=keyring_path,
        tls_cert_file=certificate_path,
        tls_key_file=private_key_path,
    )

    assert config.auth_mode == "individual"


def test_individual_authentication_rejects_legacy_static_token(tmp_path) -> None:
    certificate_path = tmp_path / "server.crt"
    private_key_path = tmp_path / "server.key"
    certificate_path.write_text("test certificate", encoding="utf-8")
    private_key_path.write_text("test private key", encoding="utf-8")
    with pytest.raises(ValidationError, match="must not be set when AUTH_MODE=individual"):
        Settings(
            _env_file=None,
            app_env="production",
            auth_mode="individual",
            api_auth_token="a-legacy-static-token-with-more-than-32-chars",
            field_encryption_key_file=tmp_path / "keyring.json",
            tls_cert_file=certificate_path,
            tls_key_file=private_key_path,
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
    repository = _repository(tmp_path / "auth.sqlite3")
    user = repository.create_user(
        "individual.user",
        hash_password("a-long-test-password"),
        name="Individual User",
        email="individual.user@example.test",
    )
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository, raising=False)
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
        assert profile.json()["email"] == user["email"]
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    finally:
        repository.close()


def test_individual_login_rejects_invalid_credentials(monkeypatch, tmp_path) -> None:
    repository = _repository(tmp_path / "auth.sqlite3")
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository, raising=False)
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
    repository = _repository(tmp_path / "auth.sqlite3")
    users = {
        role: repository.create_user(
            f"{role}.user",
            hash_password(f"{role}-test-password"),
            role=role,
            name=f"{role.title()} User",
            email=f"{role}.user@example.test",
        )
        for role in ("admin", "operator", "viewer")
    }
    monkeypatch.setattr(settings, "auth_mode", "individual")
    monkeypatch.setattr(settings, "api_auth_token", None)
    monkeypatch.setattr(app.state, "auth_repository", repository, raising=False)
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


def test_production_settings_reject_private_external_urls(tmp_path: Path) -> None:
    certificate_path = tmp_path / "server.crt"
    private_key_path = tmp_path / "server.key"
    certificate_path.write_text("test certificate", encoding="utf-8")
    private_key_path.write_text("test private key", encoding="utf-8")
    with pytest.raises(ValidationError, match="must not target localhost"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="a-strong-static-token-with-more-than-32-chars",
            earth_search_url="http://127.0.0.1:8080",
            tls_cert_file=certificate_path,
            tls_key_file=private_key_path,
        )


def test_production_settings_reject_http_external_urls(tmp_path: Path) -> None:
    certificate_path = tmp_path / "server.crt"
    private_key_path = tmp_path / "server.key"
    certificate_path.write_text("test certificate", encoding="utf-8")
    private_key_path.write_text("test private key", encoding="utf-8")
    with pytest.raises(ValidationError, match="must use HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="a-strong-static-token-with-more-than-32-chars",
            earth_search_url="http://earth-search.example.test",
            tls_cert_file=certificate_path,
            tls_key_file=private_key_path,
        )


def test_production_settings_require_long_static_token_and_tls_files(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="short",
            tls_cert_file=tmp_path / "server.crt",
            tls_key_file=tmp_path / "server.key",
        )

    with pytest.raises(ValidationError, match="TLS certificate and key files must exist"):
        Settings(
            _env_file=None,
            app_env="production",
            api_auth_token="a-strong-static-token-with-more-than-32-chars",
            tls_cert_file=tmp_path / "missing.crt",
            tls_key_file=tmp_path / "missing.key",
        )


def test_expensive_tile_get_is_rate_limited(monkeypatch) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    monkeypatch.setattr(main_module, "_rate_windows", defaultdict(deque))
    client = TestClient(app)

    path = "/api/tiles/missing/rgb/0/0/0.png"
    first = client.get(path)
    second = client.get(path)

    assert first.status_code == 404
    assert second.status_code == 429
    assert second.headers["Retry-After"] == "60"
