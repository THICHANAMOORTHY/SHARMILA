from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "BatteryChain AI"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = "development"
    APP_HOST: str = "0.0.0.0"
    APP_PORT: int = 8000
    LOG_LEVEL: str = "INFO"

    # Supabase / PostgreSQL
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    DATABASE_URL: str = ""
    JWT_ISSUER: str = ""
    JWT_AUDIENCE: str = "authenticated"

    # Explicit Local Dev Fallback (active ONLY when SUPABASE_URL is unset)
    DEV_AUTH_MODE: bool = True
    LOCAL_JWT_SECRET: str = Field(default_factory=lambda: secrets.token_urlsafe(32))

    # CORS & Rate Limiting
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    RATE_LIMIT_PER_MINUTE: int = 240

    # Device / Simulator Authentication
    DEVICE_API_KEY: str = "dev-esp32-bootstrap-key"
    SIMULATOR_API_KEY: str = "dev-simulator-key"

    # Paths
    MODEL_DIRECTORY: str = str(ROOT_DIR / "machine-learning" / "models")
    REPORTS_DIRECTORY: str = str(BACKEND_DIR / "generated_reports")
    UPLOADS_DIRECTORY: str = str(BACKEND_DIR / "uploads")
    LOCAL_SQLITE_PATH: str = str(BACKEND_DIR / "batterychain_local.db")

    # Notifications / Email
    EMAIL_PROVIDER: str = "local_console"  # local_console | smtp
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    EMAIL_FROM: str = "noreply@batterychain.local"
    ALERT_COOLDOWN_SECONDS: int = 300

    # Future Blockchain Flag
    BLOCKCHAIN_ENABLED: bool = False

    @property
    def allowed_origins_list(self) -> List[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def supabase_configured(self) -> bool:
        return bool(self.SUPABASE_URL.strip() and self.SUPABASE_ANON_KEY.strip())

    @property
    def effective_database_url(self) -> str:
        if self.DATABASE_URL.strip():
            url = self.DATABASE_URL.strip()
            if url.startswith("postgres://"):
                url = "postgresql+psycopg://" + url[len("postgres://") :]
            elif url.startswith("postgresql://") and "+psycopg" not in url:
                url = "postgresql+psycopg://" + url[len("postgresql://") :]
            return url
        if self.APP_ENV == "production":
            raise RuntimeError("DATABASE_URL must be configured in production mode.")
        return f"sqlite:///{Path(self.LOCAL_SQLITE_PATH).as_posix()}"

    @property
    def database_backend_label(self) -> str:
        url = self.effective_database_url
        return "postgresql" if url.startswith("postgresql") else "sqlite_local_dev"

    @property
    def auth_provider_label(self) -> str:
        if self.supabase_configured:
            return "supabase"
        if self.DEV_AUTH_MODE:
            return "local_dev_jwt"
        return "unconfigured"


@lru_cache
def get_settings() -> Settings:
    return Settings()
