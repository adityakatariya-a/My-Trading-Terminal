from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TIMEFRAME_VALUES = ("1m", "3m", "5m", "15m", "1h", "1d")
Timeframe = Literal["1m", "3m", "5m", "15m", "1h", "1d"]
Decision = Literal["long_setup", "short_setup", "no_trade"]


class AnalysisRequest(BaseModel):
    symbol: str = Field(min_length=3, max_length=32, examples=["BTC-USD"])
    timeframe: Timeframe = "15m"
    strategy_key: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=200, ge=50, le=500)

    @field_validator("symbol")
    @classmethod
    def _normalise(cls, value: str) -> str:
        return value.strip().upper()


class TakeProfitRead(BaseModel):
    label: str
    price: float
    rr: float
    size_pct: int


class SetupRead(BaseModel):
    direction: Literal["long", "short"]
    strategy: str
    strategy_label: str
    entry: float
    stop: float
    take_profits: list[TakeProfitRead]
    size: float
    score: int
    net_edge_bps: float
    cost_bps: float
    invalidation: str
    expires_at: datetime


class AnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    timeframe: str
    decision: Decision
    score: int | None
    reference_price: float
    indicators: list[dict[str, Any]]
    structure: list[dict[str, Any]]
    levels: list[dict[str, Any]]
    no_trade_reasons: list[dict[str, Any]]
    provider: str
    data_status: str
    data_snapshot_hash: str
    engine_version: str
    indicator_set_version: str
    as_of: datetime
    created_at: datetime
    setup: SetupRead | None = None


class AnalysisSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    timeframe: str
    decision: Decision
    score: int | None
    reference_price: float
    as_of: datetime
    created_at: datetime
