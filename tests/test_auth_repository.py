from __future__ import annotations

import hashlib
import sqlite3

import pytest

from app.auth.passwords import hash_password, verify_password
from app.auth.repository import AuthRepository
from app.catalog.repository import CatalogRepository
from scripts.migrate_sqlite_to_postgres import inspect_sqlite


def test_tokens_are_hashed_revocable_and_disabled_users_are_rejected(tmp_path) -> None:
    database_path = tmp_path / "auth.sqlite3"
    repository = AuthRepository(f"sqlite:///{database_path}")
    try:
        password_hash = hash_password("a-long-test-password")
        user = repository.create_user("Test.User", password_hash)
        token, _expires_at = repository.issue_token(user["id"], 30)

        assert repository.authenticate(token)["username"] == "test.user"
        with sqlite3.connect(database_path) as connection:
            stored_token_hash = connection.execute(
                "SELECT token_hash FROM auth_tokens"
            ).fetchone()[0]
            stored_password_hash = connection.execute(
                "SELECT password_hash FROM auth_users"
            ).fetchone()[0]
        assert stored_token_hash == hashlib.sha256(token.encode()).hexdigest()
        assert token not in stored_token_hash
        assert stored_password_hash.startswith("$argon2id$")
        assert verify_password(stored_password_hash, "a-long-test-password")

        assert repository.set_user_active("TEST.USER", False)
        assert repository.authenticate(token) is None
        assert repository.set_user_active("test.user", True)
        assert repository.authenticate(token) is None
    finally:
        repository.close()


def test_resetting_password_revokes_sessions_and_username_is_normalized(tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    try:
        user = repository.create_user(" Example.User ", hash_password("old-password-123"))
        token, _expires_at = repository.issue_token(user["id"], 30)

        assert repository.update_password(
            "EXAMPLE.USER",
            hash_password("replacement-password-456"),
        )
        assert repository.get_user("example.user")["username"] == "example.user"
        assert repository.authenticate(token) is None
        assert not verify_password(
            repository.get_user_with_password("example.user")["password_hash"],
            "old-password-123",
        )
        assert verify_password(
            repository.get_user_with_password("example.user")["password_hash"],
            "replacement-password-456",
        )
    finally:
        repository.close()


def test_repository_rejects_invalid_usernames_and_token_lifetimes(tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    try:
        with pytest.raises(ValueError, match="Username"):
            repository.create_user("bad username", hash_password("long-password-123"))
        with pytest.raises(ValueError, match="Unsupported role"):
            repository.create_user(
                "valid.user",
                hash_password("long-password-123"),
                role="superuser",
            )
        user = repository.create_user("valid.user", hash_password("long-password-123"))
        with pytest.raises(ValueError, match="Token lifetime"):
            repository.issue_token(user["id"], 0)
    finally:
        repository.close()


def test_last_active_administrator_cannot_be_disabled_or_demoted(tmp_path) -> None:
    repository = AuthRepository(f"sqlite:///{tmp_path / 'auth.sqlite3'}")
    try:
        repository.create_user(
            "sole.admin",
            hash_password("admin-test-password"),
            role="admin",
        )
        with pytest.raises(ValueError, match="last active administrator"):
            repository.set_user_active("sole.admin", False)
        with pytest.raises(ValueError, match="last active administrator"):
            repository.set_user_role("sole.admin", "viewer")
    finally:
        repository.close()


def test_existing_sqlite_accounts_receive_viewer_role_without_data_loss(tmp_path) -> None:
    database_path = tmp_path / "legacy-auth.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE auth_users (
                id TEXT PRIMARY KEY,
                username VARCHAR(64) UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                is_active BOOLEAN NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE auth_tokens (
                token_hash VARCHAR(64) PRIMARY KEY,
                user_id TEXT NOT NULL REFERENCES auth_users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                revoked_at TEXT
            );
            """
        )
        connection.execute(
            "INSERT INTO auth_users VALUES (?, ?, ?, ?, ?)",
            ("legacy-id", "legacy.user", "stored-hash", True, "2024-01-01T00:00:00+00:00"),
        )

    repository = AuthRepository(f"sqlite:///{database_path}")
    try:
        user = repository.get_user("legacy.user")
        assert user["id"] == "legacy-id"
        assert user["role"] == "viewer"
    finally:
        repository.close()


def test_auth_tables_coexist_with_sqlite_catalog_schema(tmp_path) -> None:
    database_path = tmp_path / "hub_catalog.sqlite3"
    catalog = CatalogRepository(database_path)
    catalog.upsert_scenes([{"id": "scene-1", "source": "fixture"}])
    auth = AuthRepository(f"sqlite:///{database_path}")
    try:
        auth.create_user("catalog.user", hash_password("catalog-test-password"))

        assert catalog.get_scene("scene-1")["id"] == "scene-1"
        assert auth.get_user("catalog.user")["username"] == "catalog.user"
        report = inspect_sqlite(database_path)
        assert report["counts"]["auth_users"] == 1
        assert report["counts"]["auth_tokens"] == 0
    finally:
        auth.close()


def test_expired_tokens_are_not_accepted(tmp_path) -> None:
    database_path = tmp_path / "auth.sqlite3"
    repository = AuthRepository(f"sqlite:///{database_path}")
    try:
        user = repository.create_user("expiry.user", hash_password("expiry-test-password"))
        token, _expires_at = repository.issue_token(user["id"], 30)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with sqlite3.connect(database_path) as connection:
            connection.execute(
                "UPDATE auth_tokens SET expires_at=? WHERE token_hash=?",
                ("2000-01-01T00:00:00+00:00", token_hash),
            )

        assert repository.authenticate(token) is None
    finally:
        repository.close()
