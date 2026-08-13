from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import AnyHttpUrl, field_validator
from typing import List, Optional
import secrets


class Settings(BaseSettings):
    """
    Application settings loaded from environment variables.
    Pydantic-settings automatically reads from .env file.
    All values are type-validated at startup — if something is wrong,
    the app refuses to start. This is intentional and production-safe.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Application ─────────────────────────────────────────────────
    APP_NAME: str = "PTOS - Productive Time on System"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"

    # ── Security ────────────────────────────────────────────────────
    SECRET_KEY: str = secrets.token_urlsafe(32)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # ── Database ────────────────────────────────────────────────────
    DATABASE_URL: str
    POSTGRES_USER: str
    POSTGRES_PASSWORD: str
    POSTGRES_DB: str
    POSTGRES_HOST: str = "db"
    POSTGRES_PORT: int = 5432

    # ── Redis ───────────────────────────────────────────────────────
    REDIS_URL: str
    REDIS_PASSWORD: str
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379

    # ── Celery ──────────────────────────────────────────────────────
    CELERY_BROKER_URL: str
    CELERY_RESULT_BACKEND: str

    # ── Flower ───────────────────────────────────────
    FLOWER_USER: str = "admin"
    FLOWER_PASSWORD: str = "flowerpassword"
    
    # ── CORS ────────────────────────────────────────────────────────
    ALLOWED_ORIGINS: str = "http://localhost:3000"

    @field_validator("ALLOWED_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str) -> str:
        # Store as raw string; parse in property below
        return v

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]

    # ── Scoring Weights ─────────────────────────────────────────────
    PRODUCTIVE_APP_WEIGHT: float = 60.0
    BROWSER_ACTIVITY_WEIGHT: float = 25.0
    IDLE_PENALTY_WEIGHT: float = 15.0

    # ── Cache TTLs (seconds) ────────────────────────────────────────
    SCORE_CACHE_TTL: int = 300          # 5 minutes
    DASHBOARD_CACHE_TTL: int = 60       # 1 minute
    USER_CACHE_TTL: int = 600           # 10 minutes

    # ── Gemini API Integration ──────────────────────────────────────
    GEMINI_API_KEY: Optional[str] = None
    GEMINI_MODEL: str = "gemini-1.5-flash"

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_development(self) -> bool:
        return self.ENVIRONMENT == "development"


# Singleton instance used across the entire app
# Import this wherever you need settings: from app.core.config import settings
settings = Settings()