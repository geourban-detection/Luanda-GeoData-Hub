from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from app.auth.passwords import hash_password, verify_password
from app.core.config import get_settings

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
settings = get_settings()
_DUMMY_PASSWORD_HASH = hash_password("not-a-valid-account-password")


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.@-]+$")
    password: SecretStr = Field(min_length=12, max_length=1024)


def _repository(request: Request):
    repository = getattr(request.app.state, "auth_repository", None)
    if repository is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Individual authentication is not configured",
        )
    return repository


@router.post("/login")
def login(body: LoginRequest, request: Request) -> dict:
    if settings.auth_mode != "individual":
        raise HTTPException(status_code=404, detail="Not found")
    repository = _repository(request)
    user = repository.get_user_with_password(body.username)
    password_hash = (
        user["password_hash"] if user is not None else _DUMMY_PASSWORD_HASH
    )
    password_matches = verify_password(
        password_hash,
        body.password.get_secret_value(),
    )
    if (
        user is None
        or not user["is_active"]
        or not password_matches
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token, expires_at = repository.issue_token(
        user["id"],
        settings.auth_token_ttl_days,
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at,
    }


@router.get("/me")
def current_user(request: Request) -> dict:
    user = getattr(request.state, "authenticated_user", None)
    if user is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return {
        "id": user["id"],
        "username": user["username"],
        "name": user["name"],
        "email": user["email"],
        "role": user["role"],
    }


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> None:
    repository = _repository(request)
    token = getattr(request.state, "bearer_token", None)
    if token is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    repository.revoke_token(token)


