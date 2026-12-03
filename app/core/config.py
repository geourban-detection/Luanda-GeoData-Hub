from functools import lru_cache
from ipaddress import ip_address
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Luanda GeoData Hub"
    app_env: str = "development"
    data_dir: Path = Path("./data")
    raw_data_dir: Path = Path("./data/raw")
    processed_data_dir: Path = Path("./data/processed")
    catalog_data_dir: Path = Path("./data/catalog")
    composites_data_dir: Path = Path("./data/composites")
    derived_data_dir: Path = Path("./data/derived")
    cache_data_dir: Path = Path("./data/cache")
    temporary_data_dir: Path = Path("./data/temporary")
    earth_search_url: str = "https://earth-search.aws.element84.com/v1"
    planetary_computer_stac_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    oam_api_url: str = "https://api.openaerialmap.org"
    postgres_db: str = "geodata"
    postgres_user: str = "geodata"
    postgres_password: str = ""
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://geodata:geodata@localhost:5432/geodata"
    catalog_backend: Literal["sqlite", "postgresql"] = "sqlite"
    job_queue_backend: Literal["database", "rq"] = "database"
    redis_url: str = "redis://localhost:6379/0"
    rq_queue_name: str = "geodata"
    rq_job_timeout_seconds: int = 3600
    auth_mode: Literal["static", "individual"] = "static"
    auth_token_ttl_days: int = 30
    api_auth_token: SecretStr | None = None
    field_encryption_key_file: Path = Path("./secrets/field-encryption-keyring.json")
    tls_cert_file: Path | None = None
    tls_key_file: Path | None = None
    cors_origins: str = ""
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60
    auth_login_limit_per_minute: int = 10

    @model_validator(mode="after")
    def require_authentication_for_production(self) -> "Settings":
        if self.auth_mode == "individual" and self.api_auth_token:
            raise ValueError(
                "API_AUTH_TOKEN must not be set when AUTH_MODE=individual"
            )
        if (
            self.app_env.lower() == "production"
            and self.auth_mode == "static"
            and not self.api_auth_token
        ):
            raise ValueError("API_AUTH_TOKEN is required when APP_ENV=production")
        if (
            self.app_env.lower() == "production"
            and self.auth_mode == "static"
            and self.api_auth_token
            and len(self.api_auth_token.get_secret_value()) < 32
        ):
            raise ValueError("API_AUTH_TOKEN must be at least 32 characters in production")
        if bool(self.tls_cert_file) != bool(self.tls_key_file):
            raise ValueError("TLS_CERT_FILE and TLS_KEY_FILE must be configured together")
        if self.app_env.lower() == "production" and not self.tls_cert_file:
            raise ValueError("TLS_CERT_FILE and TLS_KEY_FILE are required in production")
        if (
            self.app_env.lower() == "production"
            and self.tls_cert_file
            and self.tls_key_file
            and (
                not self.tls_cert_file.is_file()
                or not self.tls_key_file.is_file()
            )
        ):
            raise ValueError("TLS certificate and key files must exist in production")
        if (
            self.app_env.lower() == "production"
            and self.auth_mode == "individual"
            and not self.field_encryption_key_file.is_file()
        ):
            raise ValueError(
                "FIELD_ENCRYPTION_KEY_FILE must point to a keyring in production"
            )
        if self.api_auth_token and not self.api_auth_token.get_secret_value().strip():
            raise ValueError("API_AUTH_TOKEN must not be empty")
        if not 1 <= self.auth_token_ttl_days <= 365:
            raise ValueError("AUTH_TOKEN_TTL_DAYS must be between 1 and 365")
        if self.rate_limit_per_minute < 1:
            raise ValueError("RATE_LIMIT_PER_MINUTE must be at least 1")
        if self.auth_login_limit_per_minute < 1:
            raise ValueError("AUTH_LOGIN_LIMIT_PER_MINUTE must be at least 1")
        if self.catalog_backend == "postgresql" and not self.database_url:
            raise ValueError("DATABASE_URL is required for the PostgreSQL catalog backend")
        if self.job_queue_backend == "rq":
            redis = urlsplit(self.redis_url)
            if redis.scheme not in {"redis", "rediss"} or not redis.hostname:
                raise ValueError("REDIS_URL must be a redis:// or rediss:// URL")
            if not self.rq_queue_name.strip():
                raise ValueError("RQ_QUEUE_NAME must not be empty")
            if self.rq_job_timeout_seconds < 1:
                raise ValueError("RQ_JOB_TIMEOUT_SECONDS must be at least 1")
        for name, value in (
            ("EARTH_SEARCH_URL", self.earth_search_url),
            ("PLANETARY_COMPUTER_STAC_URL", self.planetary_computer_stac_url),
            ("OAM_API_URL", self.oam_api_url),
        ):
            try:
                parsed = urlsplit(value)
                port = parsed.port
            except ValueError as exc:
                raise ValueError(f"{name} must be a valid HTTP(S) URL") from exc
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError(f"{name} must be an HTTP(S) URL")
            if parsed.scheme == "https" and port not in {None, 443}:
                raise ValueError(f"{name} must use HTTPS port 443")
            if parsed.username or parsed.password:
                raise ValueError(f"{name} must not contain credentials")
            if parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError(f"{name} must not target localhost")
            if parsed.scheme == "http" and self.app_env.lower() == "production":
                raise ValueError(f"{name} must use HTTPS in production")
            try:
                address = ip_address(parsed.hostname)
            except ValueError:
                address = None
            if address is not None and (address.is_private or address.is_loopback):
                raise ValueError(f"{name} must not target private or loopback addresses")
        if self.app_env.lower() == "production" and "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must not contain wildcards in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
