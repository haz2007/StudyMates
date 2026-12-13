from functools import lru_cache
from typing import Annotated, Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Good enough for local development and tests; production must set JWT_SECRET.
DEV_JWT_SECRET = "dev-only-jwt-secret-do-not-use-in-production"


class Settings(BaseSettings):
    """Application settings, read from environment variables (and `.env` locally)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "StudyMates API"
    app_env: Literal["local", "test", "production"] = "local"
    app_version: str = "0.5.0"

    database_url: str = "postgresql+asyncpg://studymates:studymates@localhost:5432/studymates"
    redis_url: str = "redis://localhost:6379/0"

    # Comma-separated in the environment: CORS_ORIGINS=http://localhost:5173,https://studymates.ru
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    # Where links in emails point to (invitations, password reset).
    frontend_url: str = "http://localhost:5173"

    log_level: str = "INFO"
    log_json: bool = False

    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    access_token_ttl_minutes: int = 15
    refresh_token_ttl_days: int = 30
    password_reset_ttl_minutes: int = 60
    invitation_ttl_days: int = 7
    # Auth cookies are sent over HTTPS only; must be true in production.
    cookie_secure: bool = False

    # Busy time is expanded this many days ahead; feeds by link are re-read this often.
    schedule_horizon_days: int = 180
    ics_sync_interval_minutes: int = 360

    telegram_bot_token: SecretStr | None = None
    telegram_bot_username: str = Field(default="", pattern=r"^[A-Za-z0-9_]{0,32}$")
    telegram_webhook_secret: SecretStr | None = None

    @property
    def telegram_configured(self) -> bool:
        return bool(
            self.telegram_bot_token
            and self.telegram_bot_token.get_secret_value()
            and self.telegram_bot_username
            and self.telegram_webhook_secret
            and self.telegram_webhook_secret.get_secret_value()
        )

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_starttls: bool = False
    mail_from: str = "StudyMates <no-reply@studymates.ru>"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_csv(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def require_production_secrets(self) -> Self:
        if self.app_env == "production":
            secret = self.jwt_secret.get_secret_value()
            if secret == DEV_JWT_SECRET or len(secret) < 32:
                raise ValueError("JWT_SECRET must be a random string of 32+ characters")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
