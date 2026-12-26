from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
DEFAULT_STORAGE_ROOT = Path("/tmp/volterra") if IS_VERCEL else BASE_DIR


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "VOLTERRA – Energy Consumption Intelligence Platform"
    APP_ENV: str = "production" if IS_VERCEL else "development"
    DEBUG: bool = False

    SECRET_KEY: str = "volterra-dev-secret-key-replace-in-production-0f9a8c"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720

    DATABASE_URL: str = ""
    REDIS_URL: str = "redis://localhost:6379/0"

    MQTT_HOST: str = "localhost"
    MQTT_PORT: int = 1883
    MQTT_USERNAME: str = ""
    MQTT_PASSWORD: str = ""
    MQTT_TOPIC_PREFIX: str = "volterra/devices"

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONSUMER_GROUP: str = "volterra-energy-consumers"
    KAFKA_AUTO_OFFSET_RESET: str = "latest"

    GRAFANA_URL: str = "http://localhost:3001"
    PROMETHEUS_URL: str = "http://localhost:9090"

    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    BOOTSTRAP_ADMIN_EMAIL: str = "admin@volterra.energy"
    BOOTSTRAP_ADMIN_NAME: str = "Volterra Administrator"
    BOOTSTRAP_ADMIN_PASSWORD: str = "VolterraAdmin!2026"

    UPLOAD_DIR: Path = DEFAULT_STORAGE_ROOT / "data" / "uploads"
    MODELS_DIR: Path = DEFAULT_STORAGE_ROOT / "models_store"
    REPORTS_DIR: Path = DEFAULT_STORAGE_ROOT / "reports_store"

    @model_validator(mode="after")
    def _configure_database_and_paths(self) -> "Settings":
        raw_db = self.DATABASE_URL.strip() or os.environ.get("POSTGRES_URL", "").strip()
        if not raw_db:
            db_dir = (Path("/tmp/volterra/data") if IS_VERCEL else (BASE_DIR / "data"))
            raw_db = f"sqlite:///{(db_dir / 'volterra.db').as_posix()}"
        elif raw_db.startswith("postgres://"):
            raw_db = raw_db.replace("postgres://", "postgresql+psycopg://", 1)
        elif raw_db.startswith("postgresql://"):
            raw_db = raw_db.replace("postgresql://", "postgresql+psycopg://", 1)
        self.DATABASE_URL = raw_db
        return self

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        vercel_url = os.environ.get("VERCEL_URL", "").strip()
        if vercel_url:
            origins.append(f"https://{vercel_url}")
        return origins

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")

    def ensure_directories(self) -> None:
        data_root = Path("/tmp/volterra/data") if IS_VERCEL else (BASE_DIR / "data")
        for path in [data_root, self.UPLOAD_DIR, self.MODELS_DIR, self.REPORTS_DIR]:
            os.makedirs(path, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings
