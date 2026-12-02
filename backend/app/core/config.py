from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables (and `.env` locally)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "StudyMates API"
    app_env: Literal["local", "test", "production"] = "local"
    app_version: str = "0.1.0"

    database_url: str = "postgresql+asyncpg://studymates:studymates@localhost:5432/studymates"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated in the environment: CORS_ORIGINS=http://localhost:5173,https://studymates.ru
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )

    log_level: str = "INFO"
    log_json: bool = False

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
