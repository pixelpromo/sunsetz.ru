from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    bot_token: SecretStr
    webhook_secret: SecretStr | None = None
    database_url: str = "postgresql+asyncpg://catch_the_sun:change_me@localhost:5432/catch_the_sun"
    ydb_endpoint: str | None = None
    ydb_database: str | None = None
    app_env: str = "development"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
