from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "twiggy-genie-api"
    APP_VERSION: str = "0.2.0"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-insecure-secret-key"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    SIMULATOR_ENABLED: bool = True
    SIMULATOR_STEP_DELAY_SECONDS: float = 5.0
    CONFIRMATION_TTL_SECONDS: int = 600
    HIGH_VALUE_ORDER_THRESHOLD_INR: int = 2000
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    MCP_SERVER_URL: str = "http://127.0.0.1:8000/mcp"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    DATABASE_URL: str = ""
    TEST_DATABASE_URL: str = ""


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings."""
    return Settings()
