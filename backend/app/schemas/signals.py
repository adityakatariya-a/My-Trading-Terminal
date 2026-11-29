from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

SignalStatus = Literal["active", "executed", "expired", "invalidated"]
Direction = Literal["long", "short"]


class SignalCreate(BaseModel):
    """Create a signal from a stored analysis, or with explicit levels.

    Supplying ``analysis_id`` is preferred: the signal then inherits the frozen
    analysis context and cannot disagree with it.
    """

    analysis_id: uuid.UUID | None = None
    symbol: str | None = Field(default=None, max_length=32)
    direction: Direction | None = None
    timeframe: str | None = Field(default=None, max_length=8)
    entry: float | None = Field(default=None, gt=0)
    stop: float | None = Field(default=None, gt=0)
    take_profit_1: float | None = Field(default=None, gt=0)
    take_profit_2: float | None = Field(default=None, gt=0)
    take_profit_3: float | None = Field(default=None, gt=0)
    size: float | None = Field(default=None, gt=0)
    score: int | None = Field(default=None, ge=0, le=100)
    net_edge_bps: float | None = Field(default=None, ge=0)
    cost_bps: float | None = Field(default=None, ge=0)
    invalidation: str | None = Field(default=None, max_length=255)
    expires_in_minutes: int = Field(default=30, ge=1, le=60 * 24)

    @model_validator(mode="after")
    def _require_complete(self) -> "SignalCreate":
        if self.analysis_id is not None:
            return self
        required = {
            "symbol": self.symbol,
            "direction": self.direction,
            "timeframe": self.timeframe,
            "entry": self.entry,
            "stop": self.stop,
            "take_profit_1": self.take_profit_1,
            "take_profit_2": self.take_profit_2,
            "take_profit_3": self.take_profit_3,
            "size": self.size,
            "score": self.score,
            "invalidation": self.invalidation,
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            raise ValueError(
                "provide analysis_id or all of: " + ", ".join(sorted(missing))
            )
        return self


class SignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    exchange: str
    direction: Direction
    timeframe: str
    entry: float
    stop: float
    take_profit_1: float
    take_profit_2: float
    take_profit_3: float
    size: float
    score: int
    net_edge_bps: float
    cost_bps: float
    status: SignalStatus
    invalidation: str
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
    analysis_id: uuid.UUID | None = None


class SignalStatusUpdate(BaseModel):
    status: SignalStatus
    reason: str | None = Field(default=None, max_length=255)
