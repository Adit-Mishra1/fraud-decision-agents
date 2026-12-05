"""Environment-backed application settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or a local .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Fraud Decision Agents API"
    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = Field(
        default="sqlite:///./fraud_decision_agents.db",
        description="Application database URL; PostgreSQL is intended for hosted use.",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings for dependency injection."""
    return Settings()
