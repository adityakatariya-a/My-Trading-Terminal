from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.market import DataStatus


class MarketQuoteRead(BaseModel):
    """One normalised tradable quote with full provenance.

    ``exchange`` is the venue that produced the numbers, ``quote_asset`` is the
    real quote currency (USDT pairs are labelled USDT, never USD), and
    ``is_realtime`` is only true for a streamed tick — never for a REST poll.
    """

    symbol: str
    exchange: str
    exchange_symbol: str
    base_asset: str
    quote_asset: str
    last: float
    bid: float
    ask: float
    spread: float
    spread_bps: float
    volume_24h: float | None = None
    change_24h_pct: float | None = None
    data_status: DataStatus
    is_realtime: bool = False
    source: str
    fetched_at: datetime
    age_seconds: float
    notes: list[str] = Field(default_factory=list)


class UnavailableQuote(BaseModel):
    symbol: str
    reason: str


class MarketOverviewRead(BaseModel):
    generated_at: datetime
    quotes: list[MarketQuoteRead]
    unavailable: list[UnavailableQuote]
    stream_enabled: bool


class ConnectionHealthRead(BaseModel):
    provider: str
    kind: Literal["websocket", "rest"]
    status: Literal["connected", "connecting", "disconnected", "error", "disabled"]
    connected: bool
    url: str | None = None
    last_message_at: datetime | None = None
    last_message_age_seconds: float | None = None
    reconnects: int = 0
    messages: int = 0
    errors: int = 0
    last_error: str | None = None


class ProviderStatusRead(BaseModel):
    provider: str
    kind: Literal["exchange", "aggregator"]
    status: Literal["ok", "error", "unknown"]
    latency_ms: int | None = None
    checked_at: datetime | None = None
    error: str | None = None
    supported_timeframes: list[str] = Field(default_factory=list)
    used_weight_1m: int | None = None
    limit_weight_1m: int | None = None
    notes: list[str] = Field(default_factory=list)


class MarketStatusRead(BaseModel):
    generated_at: datetime
    streaming_enabled: bool
    connections: list[ConnectionHealthRead]
    providers: list[ProviderStatusRead]


class MarketPairRead(BaseModel):
    symbol: str
    exchange_symbol: str
    base_asset: str
    quote_asset: str
    exchange: str
    status: str


class MarketPairsRead(BaseModel):
    exchange: str
    fetched_at: datetime
    pairs: list[MarketPairRead]


class ReferenceCoinRead(BaseModel):
    coingecko_id: str
    symbol: str
    name: str
    price_usd: float | None = None
    market_cap_usd: float | None = None
    market_cap_rank: int | None = None
    change_24h_pct: float | None = None
    volume_24h_usd: float | None = None
    image_url: str | None = None
    fetched_at: datetime
    data_status: DataStatus = DataStatus.DELAYED
    notes: list[str] = Field(default_factory=list)


class ReferenceListRead(BaseModel):
    source: str
    fetched_at: datetime
    data_status: DataStatus = DataStatus.DELAYED
    coins: list[ReferenceCoinRead]


class StreamTickRead(BaseModel):
    symbol: str
    exchange: str
    bid: float
    ask: float
    last: float
    spread_bps: float
    event_time: datetime
    received_at: datetime
    data_status: DataStatus = DataStatus.LIVE
