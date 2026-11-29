from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.market import Candle


class InstrumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    base_asset: str
    quote_asset: str
    name: str
    instrument_type: str
    primary_exchange: str
    tick_size: float
    price_precision: int
    quantity_precision: int
    min_notional: float
    is_active: bool


class SnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    symbol: str
    provider: str
    data_status: str
    bid: float
    ask: float
    last: float
    volume_24h: float | None
    spread: float
    spread_bps: float
    fetched_at: datetime


class CandleListRead(BaseModel):
    symbol: str
    timeframe: str
    timeframe_seconds: int
    provider: str
    data_status: str
    candles: list[Candle]
    source: str = Field(
        description="'db' for stored candles, 'engine' for a fresh provider fetch"
    )


class WatchlistItemRead(BaseModel):
    symbol: str
    sort_order: int


class WatchlistCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=255)
    symbols: list[str] = Field(default_factory=list, max_length=100)
    is_default: bool = False


class WatchlistRead(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    is_default: bool
    items: list[WatchlistItemRead]
    created_at: datetime
    updated_at: datetime
