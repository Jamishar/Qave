from functools import lru_cache
import hashlib
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = ""
    database_url: str = "postgresql+asyncpg://coffee:coffee@localhost:5432/coffee_loyalty"

    webapp_url: str = ""
    webhook_url: str = ""
    webhook_secret: str = "coffee-loyalty-webhook-secret"

    admin_telegram_ids: str = ""

    coffee_shop_name: str = "Кофейня"
    timezone: str = "Asia/Tashkent"

    qr_ttl_seconds: int = 90
    invite_ttl_hours: int = 24
    init_data_max_age_seconds: int = 43200

    static_dir: str = "../frontend/dist"

    dev_mode: bool = False
    dev_telegram_id: int | None = None

    @field_validator("dev_telegram_id", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value):
        if value == "" or value is None:
            return None
        return value

    @property
    def async_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        if url.startswith("postgresql://") and "+asyncpg" not in url:
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def admin_ids(self) -> set[int]:
        ids: set[int] = set()
        for raw in self.admin_telegram_ids.split(","):
            item = raw.strip()
            if item.isdigit():
                ids.add(int(item))
        return ids

    @property
    def safe_webhook_secret(self) -> str:
        """Telegram secret_token allows only [A-Za-z0-9_-]."""
        if not self.webhook_secret:
            return ""
        return hashlib.sha256(self.webhook_secret.encode("utf-8")).hexdigest()

    @property
    def tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except Exception:
            return ZoneInfo("UTC")


@lru_cache
def get_settings() -> Settings:
    return Settings()
