from functools import lru_cache
from typing import Optional

from pydantic import BaseSettings, Field


class Settings(BaseSettings):
    app_name: str = "Harman AI Cloud"
    api_v1_prefix: str = "/v1"

    database_url: str = Field("sqlite+aiosqlite:///./harman_cloud.db", env="DATABASE_URL")
    redis_url: Optional[str] = Field(default=None, env="REDIS_URL")

    server_secret_key: str = Field("change-me", env="SERVER_SECRET")
    access_token_expire_minutes: int = Field(60, env="ACCESS_TOKEN_EXPIRE_MINUTES")

    rate_limit_license_per_minute: int = Field(10, env="RATE_LIMIT_LICENSE")
    rate_limit_memory_per_minute: int = Field(60, env="RATE_LIMIT_MEMORY")

    cors_origins: str = Field("*", env="CORS_ORIGINS")

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache
def get_settings() -> Settings:
    return Settings()
