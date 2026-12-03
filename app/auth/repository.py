from __future__ import annotations

import hashlib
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
    String,
    Text,
    create_engine,
    event,
    func,
    select,
    update,
)
from sqlalchemy import inspect as sqlalchemy_inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker

from app.auth.permissions import USER_ROLES


class AuthBase(DeclarativeBase):
    pass


class AuthUser(AuthBase):
    __tablename__ = "auth_users"
    __table_args__ = (
        CheckConstraint(
            "role IN ('admin', 'operator', 'viewer')",
            name="ck_auth_users_role",
        ),
    )

    id: Mapped[str] = mapped_column(String, primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="viewer")
    created_at: Mapped[str] = mapped_column(String, nullable=False)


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


class AuthRepository:
    def __init__(self, database_url: str):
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

    @staticmethod
    def _user_dict(user: AuthUser) -> dict[str, Any]:
        return {
            "id": user.id,
            "username": user.username,
            "is_active": user.is_active,
            "role": user.role,
            "created_at": user.created_at,
        }

    def create_user(
        self,
        username: str,
        password_hash: str,
        role: str = "viewer",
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
        user = AuthUser(
            id=str(uuid4()),
            username=normalized_username,
            password_hash=password_hash,
            is_active=True,
            role=role,
            created_at=self._now(),
        )
        try:
            with self._sessions.begin() as session:
                session.add(user)
                session.flush()
        except IntegrityError as exc:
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

    def set_user_active(self, username: str, is_active: bool) -> bool:
        normalized_username = self.normalize_username(username)
        now = self._now()
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            if user is None:
                return False
            if (
                not is_active
                and user.is_active
                and user.role == "admin"
                and self._count_active_admins(session) <= 1
            ):
                raise ValueError("Cannot disable the last active administrator")
            user.is_active = is_active
            if not is_active:
                session.execute(
                    update(AuthToken)
                    .where(
                        AuthToken.user_id == user.id,
                        AuthToken.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                )
            return True

    def set_user_role(self, username: str, role: str) -> bool:
        if role not in USER_ROLES:
            raise ValueError(f"Unsupported role: {role}")
        normalized_username = self.normalize_username(username)
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            if user is None:
                return False
            if (
                role != "admin"
                and user.role == "admin"
                and user.is_active
                and self._count_active_admins(session) <= 1
            ):
                raise ValueError("Cannot demote the last active administrator")
            user.role = role
            return True

    @staticmethod
    def _count_active_admins(session) -> int:
        return int(
            session.scalar(
                select(func.count())
                .select_from(AuthUser)
                .where(AuthUser.role == "admin", AuthUser.is_active.is_(True))
            )
            or 0
        )

    def update_password(self, username: str, password_hash: str) -> bool:
        normalized_username = self.normalize_username(username)
        now = self._now()
        with self._sessions.begin() as session:
            user = session.scalar(
                select(AuthUser).where(AuthUser.username == normalized_username)
            )
            if user is None:
                return False
            user.password_hash = password_hash
            session.execute(
                update(AuthToken)
                .where(
                    AuthToken.user_id == user.id,
                    AuthToken.revoked_at.is_(None),
                )
                .values(revoked_at=now)
            )
            return True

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
    if settings.catalog_backend == "postgresql":
        return AuthRepository(settings.database_url)
    path: Path = settings.catalog_data_dir / "hub_catalog.sqlite3"
    path.parent.mkdir(parents=True, exist_ok=True)
    return AuthRepository(f"sqlite:///{path}")
