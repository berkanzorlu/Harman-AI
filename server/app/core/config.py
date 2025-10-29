from functools import lru_cache
import logging
from pathlib import Path
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Application configuration loaded from environment variables or defaults."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Harman AI Cloud"
    api_v1_prefix: str = "/v1"

    database_url: str = Field(
        default="mysql+pymysql://root@localhost/harmanai",
        env="DATABASE_URL",
    )
    redis_url: Optional[str] = Field(default=None, env="REDIS_URL")

    server_secret_key: str = Field(default="supersecretkey", env="SERVER_SECRET")
    access_token_expire_minutes: int = Field(default=60, env="ACCESS_TOKEN_EXPIRE_MINUTES")
    admin_cookie_name: str = Field(default="harman_admin_token", env="ADMIN_COOKIE_NAME")

    rate_limit_license_per_minute: int = Field(default=10, env="RATE_LIMIT_LICENSE")
    rate_limit_memory_per_minute: int = Field(default=60, env="RATE_LIMIT_MEMORY")

    cors_origins: str = Field(default="*", env="CORS_ORIGINS")

    _env_field_map = {
        "database_url": "DATABASE_URL",
        "server_secret_key": "SERVER_SECRET",
        "access_token_expire_minutes": "ACCESS_TOKEN_EXPIRE_MINUTES",
    }

    def model_post_init(self, __context: object) -> None:  # type: ignore[override]
        missing = [
            env_name
            for field_name, env_name in self._env_field_map.items()
            if field_name not in self.model_fields_set
        ]
        if missing:
            logger.warning(
                "⚠️ Warning: missing environment variables detected; using defaults for %s.",
                ", ".join(missing),
            )


def _warn_if_env_missing() -> None:
    resolved = Path(__file__).resolve()
    parents = list(resolved.parents)
    env_path_candidates = [Path(".env")]
    for level in (2, 3):
        if level < len(parents):
            env_path_candidates.append(parents[level] / ".env")

    if not any(path.exists() for path in env_path_candidates):
        logger.warning("⚠️ Warning: .env file not found, using defaults.")


@lru_cache
def get_settings() -> Settings:
    _warn_if_env_missing()
    return Settings()
