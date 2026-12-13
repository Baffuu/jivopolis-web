from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Bot & Telegram
    bot_token: str = ""
    bot_username: str = ""
    payments_provider_token: str = ""
    webapp_url: str = "http://localhost:5173"

    # Environment
    env: Literal["dev", "prod"] = "dev"
    debug: bool = True
    dev_user_id: int = 100000001
    dev_user_name: str = "TestPlayer"

    # Database
    database_url: str = "sqlite+aiosqlite:///./jivopolis.db"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Admin, Beta Allowlist & Chats
    admin_ids_raw: str = Field(default="", alias="ADMIN_IDS")
    beta_user_ids_raw: str = Field(default="", alias="BETA_USER_IDS")
    log_chat_id: int | None = None
    casino_chat_id: int | None = None

    @staticmethod
    def _parse_id_set(raw: str) -> set[int]:
        if not raw.strip():
            return set()
        return {
            int(item.strip())
            for item in raw.split(",")
            if item.strip().isdigit()
        }

    @property
    def admin_ids(self) -> set[int]:
        return self._parse_id_set(self.admin_ids_raw)

    @property
    def beta_user_ids(self) -> set[int]:
        return self._parse_id_set(self.beta_user_ids_raw)

    def is_user_allowed(self, user_id: int) -> bool:
        """Allow everyone if BETA_USER_IDS is empty; otherwise allowlisted + admins."""
        beta = self.beta_user_ids
        if not beta:
            return True
        return user_id in (beta | self.admin_ids)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
