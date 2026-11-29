from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"

APP_VERSION = "0.2.0"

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

    # --- Phase 3: authentication -------------------------------------------
    # HS256 signing key. Required outside tests; the app refuses to issue tokens
    # with the insecure development default when ENVIRONMENT=production.
    jwt_secret: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "trading-intelligence"
    access_token_ttl_minutes: int = Field(default=60, ge=5, le=60 * 24 * 30)
    allow_registration: bool = True
    environment: str = "development"

    # --- Phase 3: cache -----------------------------------------------------
    # Redis is the preferred cache when reachable; the Postgres TTL cache is
    # the automatic fallback so the engine still works without Redis.
    redis_url: str | None = None
    redis_key_prefix: str = "ti:"

    # --- Phase 3: risk defaults --------------------------------------------
    default_capital_minor: int = Field(default=5_000_000, ge=0)
    default_risk_per_trade_bps: int = Field(default=50, ge=1, le=1000)
    default_daily_loss_limit_minor: int = Field(default=100_000, ge=0)
    default_weekly_loss_limit_minor: int = Field(default=250_000, ge=0)
    default_max_positions: int = Field(default=4, ge=1, le=50)
    default_max_consecutive_losses: int = Field(default=3, ge=1, le=100)
    default_max_portfolio_exposure_pct: float = Field(default=100.0, ge=0)
    default_min_rr: float = Field(default=1.2, gt=0)
    default_max_spread_bps: float = Field(default=5.0, ge=0)
    default_min_net_edge_bps: float = Field(default=20.0, ge=0)
    default_min_score: int = Field(default=65, ge=0, le=100)

    # USD -> INR reference rate used to convert USD-pair notionals into the
    # account currency. Daily cadence upstream, so it is treated as *delayed*.
    fx_usd_inr: float = Field(default=92.9446, gt=0)

    # Taker fee assumption used by the deterministic risk + cost model.
    taker_fee_bps: float = Field(default=60.0, ge=0)
    slippage_bps: float = Field(default=2.0, ge=0)

    # --- Phase 4: market data engine ---------------------------------------
    # Live streaming is optional; REST polling still works with it disabled.
    enable_streaming: bool = True
    stream_symbols: tuple[str, ...] = DEFAULT_WATCHLIST
    coingecko_api_key: str | None = None
    coingecko_cache_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    pairs_cache_ttl_seconds: int = Field(default=600, ge=60, le=3600)
    overview_cache_ttl_seconds: int = Field(default=5, ge=0, le=60)

    # --- Phase 3: background tasks -----------------------------------------
    enable_background_tasks: bool = True
    metrics_refresh_seconds: int = Field(default=300, ge=30)

    @property
    def llm_configured(self) -> bool:
        return bool(self.llm_api_key and self.llm_model)

    @property
    def is_production(self) -> bool:
        return self.environment.lower() in {"production", "prod"}

    @model_validator(mode="after")
    def _guard_production_secret(self) -> "Settings":
        if self.is_production and self.jwt_secret == "dev-insecure-change-me":
            raise ValueError(
                "JWT_SECRET must be set to a strong random value in production."
            )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
