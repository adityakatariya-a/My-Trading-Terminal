from __future__ import annotations

import math
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TIMEFRAMES: dict[str, int] = {
    "1m": 60,
    "3m": 180,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "1d": 86400,
}


class DataStatus(str, Enum):
    """Provenance of market data. There is deliberately no 'mock' value."""

    LIVE = "live"
    DELAYED = "delayed"
    HISTORICAL = "historical"
    UNAVAILABLE = "unavailable"


class ProviderStatus(str, Enum):
    OK = "ok"
    ERROR = "error"
    UNKNOWN = "unknown"


class Candle(BaseModel):
    model_config = ConfigDict(frozen=True)

    open_time: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    is_final: bool = False

    @field_validator("open_time")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @model_validator(mode="after")
    def _sane_ohlc(self) -> "Candle":
        values = (self.open, self.high, self.low, self.close, self.volume)
        if not all(math.isfinite(v) for v in values):
            raise ValueError("candle contains non-finite values")
        if min(self.open, self.close) < 0 or self.volume < 0:
            raise ValueError("candle contains negative price or volume")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("candle high is inconsistent")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("candle low is inconsistent")
        return self


class CandleSeries(BaseModel):
    symbol: str
    timeframe: str
    timeframe_seconds: int
    provider: str
    data_status: DataStatus
    cached: bool = False
    cache_age_seconds: float | None = None
    fetched_at: datetime
    candles: list[Candle]
    warnings: list[str] = Field(default_factory=list)

    @field_validator("fetched_at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class TickerQuote(BaseModel):
    symbol: str
    provider: str
    data_status: DataStatus
    cached: bool = False
    cache_age_seconds: float | None = None
    fetched_at: datetime
    bid: float
    ask: float
    last: float
    volume_24h: float | None = None
    spread: float
    spread_bps: float
    change_24h_pct: float | None = None
    warnings: list[str] = Field(default_factory=list)

    @field_validator("fetched_at")
    @classmethod
    def _aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class ProviderState(BaseModel):
    provider: str
    status: ProviderStatus
    latency_ms: int | None = None
    checked_at: datetime
    error: str | None = None
    supported_timeframes: list[str] = Field(default_factory=list)


class DatabaseHealth(BaseModel):
    status: Literal["ok", "error"]
    latency_ms: int | None = None
    error: str | None = None


class EngineHealth(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    time: datetime
    database: DatabaseHealth
    providers: list[ProviderState]
    llm_configured: bool
    execution_mode: Literal["paper"] = "paper"


class Watchlist(BaseModel):
    symbols: list[str]
    source: Literal["configured"] = "configured"
    note: str = (
        "Configured watchlist, not live market data. Quotes are fetched per symbol."
    )


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ErrorDetail
    data_status: DataStatus = DataStatus.UNAVAILABLE
