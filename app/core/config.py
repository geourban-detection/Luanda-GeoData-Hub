from functools import lru_cache
from pathlib import Path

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
    api_auth_token: SecretStr | None = None
    cors_origins: str = ""

    @model_validator(mode="after")
    def require_authentication_for_production(self) -> "Settings":
        if self.app_env.lower() == "production" and not self.api_auth_token:
            raise ValueError("API_AUTH_TOKEN is required when APP_ENV=production")
        if self.api_auth_token and not self.api_auth_token.get_secret_value().strip():
            raise ValueError("API_AUTH_TOKEN must not be empty")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
