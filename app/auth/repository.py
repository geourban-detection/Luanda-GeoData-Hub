from __future__ import annotations

import hashlib
import json
import re
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    String,
    Text,
    create_engine,
    event,
    select,
    update,
)
from sqlalchemy import inspect as sqlalchemy_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.auth.permissions import USER_ROLES
from app.security.crypto import FieldCipher


class AuthBase(DeclarativeBase):
    pass


class AuthUser(AuthBase):
    __tablename__ = "auth_users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'operator', 'viewer')",
            name="ck_auth_users_role",
        ),
        Index(
            "uq_auth_users_email_lookup_hash",
            "email_lookup_hash",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name_ciphertext: Mapped[str | None] = mapped_column(Text)
    email_ciphertext: Mapped[str | None] = mapped_column(Text)
    email_lookup_hash: Mapped[str | None] = mapped_column(String(64))
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer")
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[str | None] = mapped_column(String)


class AuthToken(AuthBase):
    __tablename__ = "auth_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at: Mapped[str] = mapped_column(String, nullable=False)
    expires_at: Mapped[str] = mapped_column(String, nullable=False, index=True)
    revoked_at: Mapped[str | None] = mapped_column(String)


class AuthAuditEvent(AuthBase):
    __tablename__ = "auth_audit_events"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    actor: Mapped[str] = mapped_column(String(128), nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    target_user_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("auth_users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    details_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False, index=True)


class AuthRepository:
    def __init__(self, database_url: str, field_cipher: FieldCipher | None = None):
        self.field_cipher = field_cipher
        sqlite = database_url.startswith("sqlite")
        self.engine = create_engine(
            database_url,
            pool_pre_ping=True,
            connect_args={"check_same_thread": False} if sqlite else {},
        )
        if sqlite:
            event.listen(self.engine, "connect", self._enable_sqlite_foreign_keys)
        self._sessions = sessionmaker(self.engine, expire_on_commit=False)
        if sqlite:
            AuthBase.metadata.create_all(self.engine)
            self._upgrade_sqlite_schema()

    def _upgrade_sqlite_schema(self) -> None:
        columns = {
            column["name"]
            for column in sqlalchemy_inspect(self.engine).get_columns("auth_users")
        }
        if "role" not in columns:
            with self.engine.begin() as connection:
                connection.exec_driver_sql(
                    "ALTER TABLE auth_users "
                    "ADD COLUMN role VARCHAR(16) NOT NULL DEFAULT 'viewer'"
                )
        for column, sql_type in (
            ("name_ciphertext", "TEXT"),
            ("email_ciphertext", "TEXT"),
            ("email_lookup_hash", "VARCHAR(64)"),
            ("updated_at", "VARCHAR"),
        ):
            if column not in columns:
                with self.engine.begin() as connection:
                    connection.exec_driver_sql(
                        f"ALTER TABLE auth_users ADD COLUMN {column} {sql_type}"
                    )
        with self.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE auth_users SET updated_at=created_at WHERE updated_at IS NULL"
            )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_auth_users_email_lookup_hash "
                "ON auth_users (email_lookup_hash)"
            )

    @staticmethod
    def _enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    @staticmethod
    def _now() -> str:
        return datetime.now(UTC).isoformat()

    @staticmethod
    def normalize_username(username: str) -> str:
        return username.strip().casefold()

    def _user_dict(self, user: AuthUser) -> dict[str, Any]:
        name = None
        email = None
        if user.name_ciphertext is not None or user.email_ciphertext is not None:
            if self.field_cipher is None:
                raise ValueError("Field encryption keyring is required to read user profiles")
            if user.name_ciphertext is not None:
                name = self.field_cipher.decrypt(user.name_ciphertext, "auth_users.name")
            if user.email_ciphertext is not None:
                email = self.field_cipher.decrypt(user.email_ciphertext, "auth_users.email")
        return {
            "id": user.id,
            "username": user.username,
            "name": name,
            "email": email,
            "is_active": user.is_active,
            "role": user.role,
            "created_at": user.created_at,
            "updated_at": user.updated_at or user.created_at,
        }

    @staticmethod
    def _normalize_email(email: str) -> str:
        normalized = email.strip().casefold()
        if (
            len(normalized) > 254
            or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized) is None
        ):
            raise ValueError("Email address is invalid")
        return normalized

    @staticmethod
    def _validate_name(name: str) -> str:
        normalized = name.strip()
        if not 1 <= len(normalized) <= 120 or any(ord(char) < 32 for char in normalized):
            raise ValueError("Name must contain 1-120 printable characters")
        return normalized

    def _require_field_cipher(self) -> FieldCipher:
        if self.field_cipher is None:
            raise ValueError("Field encryption keyring is required for user profiles")
        return self.field_cipher

    @staticmethod
    def _audit(
        session,
        *,
        actor: str,
        action: str,
        target_user_id: str,
        details: dict[str, Any],
    ) -> None:
        session.add(
            AuthAuditEvent(
                id=str(uuid4()),
                actor=actor[:128],
                action=action,
                target_user_id=target_user_id,
                details_json=json.dumps(details, sort_keys=True),
                created_at=AuthRepository._now(),
            )
        )

    def create_user(
        self,
        username: str,
        password_hash: str,
        role: str = "viewer",
        *,
        name: str,
        email: str,
        actor: str = "local-admin",
    ) -> dict[str, Any]:
        normalized_username = self.normalize_username(username)
        if (
            not 3 <= len(normalized_username) <= 64
            or re.fullmatch(r"[a-z0-9_.@-]+", normalized_username) is None
        ):
            raise ValueError(
                "Username must be 3-64 characters and use only letters, digits, . _ @ or -"
            )
        if role not in USER_ROLES:
            raise ValueError(f"Unsupported role: {role}")
        normalized_name = self._validate_name(name)
        normalized_email = self._normalize_email(email)
        cipher = self._require_field_cipher()
        user = AuthUser(
            id=str(uuid4()),
            username=normalized_username,
            name_ciphertext=cipher.encrypt(normalized_name, "auth_users.name"),
            email_ciphertext=cipher.encrypt(normalized_email, "auth_users.email"),
            email_lookup_hash=cipher.email_index(normalized_email),
            password_hash=password_hash,
            is_active=True,
            role=role,
            created_at=self._now(),
            updated_at=self._now(),
        )
        try:
            with self._sessions.begin() as session:
                session.add(user)
                session.flush()
                self._audit(
                    session,
                    actor=actor,
                    action="user.created",
                    target_user_id=user.id,
                    details={"role": role},
                )
        except IntegrityError as exc:
            if "email_lookup_hash" in str(exc.orig):
                raise ValueError("Email already exists") from exc
            raise ValueError("Username already exists") from exc
        return self._user_dict(user)

    def get_user(self, username: str) -> dict[str, Any] | None:
        normalized_username = self.normalize_username(username)
        with self._sessions() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            return self._user_dict(user) if user is not None else None

    def get_user_with_password(self, username: str) -> dict[str, Any] | None:
        normalized_username = self.normalize_username(username)
        with self._sessions() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            if user is None:
                return None
            return {**self._user_dict(user), "password_hash": user.password_hash}

    def list_users(self) -> list[dict[str, Any]]:
        with self._sessions() as session:
            users = session.scalars(select(AuthUser).order_by(AuthUser.username)).all()
            return [self._user_dict(user) for user in users]

    def set_user_active(
        self,
        username: str,
        is_active: bool,
        actor: str = "local-admin",
    ) -> bool:
        normalized_username = self.normalize_username(username)
        now = self._now()
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser)
                .where(AuthUser.username == normalized_username)
                .with_for_update()
            )
            if user is None:
                return False
            if user.is_active == is_active:
                return True
            if (
                not is_active
                and user.is_active
                and user.role == "admin"
                and self._count_active_admins(session) <= 1
            ):
                raise ValueError("Cannot disable the last active administrator")
            user.is_active = is_active
            user.updated_at = now
            if not is_active:
                session.execute(
                    update(AuthToken)
                    .where(
                        AuthToken.user_id == user.id,
                        AuthToken.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                )
            self._audit(
                session,
                actor=actor,
                action="user.enabled" if is_active else "user.disabled",
                target_user_id=user.id,
                details={},
            )
            return True

    def set_user_role(
        self,
        username: str,
        role: str,
        actor: str = "local-admin",
    ) -> bool:
        if role not in USER_ROLES:
            raise ValueError(f"Unsupported role: {role}")
        normalized_username = self.normalize_username(username)
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser)
                .where(AuthUser.username == normalized_username)
                .with_for_update()
            )
            if user is None:
                return False
            previous_role = user.role
            if previous_role == role:
                return True
            if (
                role != "admin"
                and user.role == "admin"
                and user.is_active
                and self._count_active_admins(session) <= 1
            ):
                raise ValueError("Cannot demote the last active administrator")
            user.role = role
            user.updated_at = self._now()
            self._audit(
                session,
                actor=actor,
                action="user.role_changed",
                target_user_id=user.id,
                details={"from": previous_role, "to": role},
            )
            return True

    @staticmethod
    def _count_active_admins(session) -> int:
        admins = session.scalars(
            select(AuthUser)
            .where(AuthUser.role == "admin", AuthUser.is_active.is_(True))
            .with_for_update()
        ).all()
        return len(admins)

    def update_password(
        self,
        username: str,
        password_hash: str,
        actor: str = "local-admin",
    ) -> bool:
        normalized_username = self.normalize_username(username)
        now = self._now()
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            if user is None:
                return False
            user.password_hash = password_hash
            user.updated_at = now
            session.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == user.id,
                    AuthToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            self._audit(
                session,
                actor=actor,
                action="user.password_reset",
                target_user_id=user.id,
                details={},
            )
            return True

    def update_user_profile(
        self,
        username: str,
        *,
        name: str,
        email: str,
        actor: str = "local-admin",
    ) -> bool:
        normalized_username = self.normalize_username(username)
        normalized_name = self._validate_name(name)
        normalized_email = self._normalize_email(email)
        cipher = self._require_field_cipher()
        try:
            with self._sessions.begin() as session:
                user = session.scalar(
                    select(AuthUser)
                    .where(AuthUser.username == normalized_username)
                    .with_for_update()
                )
                if user is None:
                    return False
                user.name_ciphertext = cipher.encrypt(normalized_name, "auth_users.name")
                user.email_ciphertext = cipher.encrypt(
                    normalized_email,
                    "auth_users.email",
                )
                user.email_lookup_hash = cipher.email_index(normalized_email)
                user.updated_at = self._now()
                self._audit(
                    session,
                    actor=actor,
                    action="user.profile_updated",
                    target_user_id=user.id,
                    details={},
                )
        except IntegrityError as exc:
            raise ValueError("Email already exists") from exc
        return True

    def reencrypt_user_profiles(self) -> int:
        cipher = self._require_field_cipher()
        updated = 0
        with self._sessions.begin() as session:
            users = session.scalars(
                select(AuthUser).with_for_update()
            ).all()
            for user in users:
                changed = False
                for column, context in (
                    ("name_ciphertext", "auth_users.name"),
                    ("email_ciphertext", "auth_users.email"),
                ):
                    value = getattr(user, column)
                    if value is not None:
                        replacement = cipher.reencrypt(value, context)
                        if replacement != value:
                            setattr(user, column, replacement)
                            changed = True
                if changed:
                    user.updated_at = self._now()
                    updated += 1
        return updated

    def list_audit_events(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._sessions() as session:
            events = session.scalars(
                select(AuthAuditEvent)
                .order_by(AuthAuditEvent.created_at.desc())
                .limit(limit)
            ).all()
            return [
                {
                    "id": event.id,
                    "actor": event.actor,
                    "action": event.action,
                    "target_user_id": event.target_user_id,
                    "details": json.loads(event.details_json),
                    "created_at": event.created_at,
                }
                for event in events
            ]

    def issue_token(
        self,
        user_id: str,
        ttl_days: int,
    ) -> tuple[str, str]:
        if not 1 <= ttl_days <= 365:
            raise ValueError("Token lifetime must be between 1 and 365 days")
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        expires_at = (now + timedelta(days=ttl_days)).isoformat()
        with self._sessions.begin() as session:
            session.add(
                AuthToken(
                    token_hash=token_hash,
                    user_id=user_id,
                    created_at=now.isoformat(),
                    expires_at=expires_at,
                    revoked_at=None,
                )
            )
        return token, expires_at

    def authenticate(self, token: str) -> dict[str, Any] | None:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        now = self._now()
        with self._sessions() as session:
            user = session.scalar(
                select(AuthUser)
                .join(AuthToken, AuthToken.user_id == AuthUser.id)
                .where(
                    AuthToken.token_hash == token_hash,
                    AuthToken.revoked_at.is_(None),
                    AuthToken.expires_at > now,
                    AuthUser.is_active.is_(True),
                )
            )
            return self._user_dict(user) if user is not None else None

    def revoke_token(self, token: str) -> bool:
        token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
        with self._sessions.begin() as session:
            result = session.execute(
                update(AuthToken)
                .where(
                    AuthToken.token_hash == token_hash,
                    AuthToken.revoked_at.is_(None),
                )
                .values(revoked_at=self._now())
            )
            return bool(result.rowcount)

    def close(self) -> None:
        self.engine.dispose()


def create_auth_repository(settings) -> AuthRepository:
    cipher = (
        FieldCipher.from_file(settings.field_encryption_key_file)
        if settings.field_encryption_key_file.is_file()
        else None
    )
    if (
        settings.app_env.lower() == "production"
        and settings.auth_mode == "individual"
        and cipher is None
    ):
        raise ValueError("Field encryption keyring is required in production")
    if settings.catalog_backend == "postgresql":
        return AuthRepository(settings.database_url, cipher)
    path: Path = settings.catalog_data_dir / "hub_catalog.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return AuthRepository(f"sqlite:///{path}", cipher)
