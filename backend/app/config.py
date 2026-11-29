from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

APP_VERSION = "0.1.0"

DEFAULT_WATCHLIST: tuple[str, ...] = (
    "BTC-USD",
    "ETH-USD",
    "SOL-USD",
    "XRP-USD",
    "DOGE-USD",
    "ADA-USD",
    "AVAX-USD",
    "LINK-USD",
)


class Settings(BaseSettings):
    """Server-side configuration. Secrets are never logged or returned."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(min_length=1)
    engine_api_token: str | None = None
    engine_host: str = "127.0.0.1"
    engine_port: int = 8000

    market_cache_ttl_seconds: int = Field(default=20, ge=0, le=300)
    market_http_timeout_seconds: float = Field(default=8.0, gt=0, le=30)
    market_max_candles: int = Field(default=500, ge=50, le=2000)

    llm_api_key: str | None = None
    llm_model: str | None = None
    llm_base_url: str = "https://openrouter.ai/api/v1"

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_model)


@lru_cache
def get_settings() -> Settings:
    return Settings()
