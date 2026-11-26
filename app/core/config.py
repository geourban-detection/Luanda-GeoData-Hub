from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Luanda GeoData Hub"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    data_dir: Path = Path("./data")
    raw_data_dir: Path = Path("./data/raw")
    processed_data_dir: Path = Path("./data/processed")
    catalog_data_dir: Path = Path("./data/catalog")
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://geodata:geodata@localhost:5432/geodata"


@lru_cache
def get_settings() -> Settings:
    return Settings()

