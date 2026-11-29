from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Direction = Literal["long", "short"]
ExitReason = Literal["take_profit", "stop_loss", "manual", "expired"]
Emotion = Literal["calm", "confident", "anxious", "frustrated", "neutral"]


class PaperTradeCreate(BaseModel):
    """Open a simulated trade.

    Either reference a stored signal (``signal_id``) or supply explicit levels.
    ``size`` may be omitted, in which case the deterministic risk service sizes
    the position from the account's configured risk limit.
    """

    signal_id: uuid.UUID | None = None
    symbol: str | None = Field(default=None, max_length=32)
    direction: Direction | None = None
    timeframe: str | None = Field(default=None, max_length=8)
    entry: float | None = Field(default=None, gt=0)
    stop: float | None = Field(default=None, gt=0)
    take_profit_1: float | None = Field(default=None, gt=0)
    take_profit_2: float | None = Field(default=None, gt=0)
    take_profit_3: float | None = Field(default=None, gt=0)
    size: float | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _require_complete(self) -> "PaperTradeCreate":
        if self.signal_id is not None:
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
        }
        missing = [name for name, value in required.items() if value is None]
        if missing:
            raise ValueError(
                "provide signal_id or all of: " + ", ".join(sorted(missing))
            )
        return self


class PaperTradeUpdate(BaseModel):
    stop: float | None = Field(default=None, gt=0)
    take_profit_1: float | None = Field(default=None, gt=0)
    take_profit_2: float | None = Field(default=None, gt=0)
    take_profit_3: float | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=1000)


class PaperTradeClose(BaseModel):
    exit_price: float = Field(gt=0)
    exit_reason: ExitReason = "manual"
    fees_minor: int = Field(default=0, ge=0)


class PaperTradeRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    symbol: str
    direction: Direction
    timeframe: str
    entry_price: float
    exit_price: float | None
    stop: float
    take_profit_1: float
    take_profit_2: float
    take_profit_3: float
    size: float
    risk_minor: int
    fees_minor: int
    realised_pnl_minor: int | None
    r_multiple: float | None
    status: Literal["open", "closed"]
    opened_at: datetime
    closed_at: datetime | None
    exit_reason: str | None
    notes: str | None
    signal_id: uuid.UUID | None = None


class JournalCreate(BaseModel):
    trade_id: uuid.UUID
    notes: str = Field(min_length=1, max_length=4000)
    emotion: Emotion = "neutral"
    rule_adherence: int = Field(default=3, ge=1, le=5)
    mistakes: list[str] = Field(default_factory=list, max_length=50)
    tags: list[str] = Field(default_factory=list, max_length=50)
    screenshots: list[dict] = Field(default_factory=list, max_length=20)


class JournalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    trade_id: uuid.UUID
    notes: str
    emotion: Emotion
    rule_adherence: int
    mistakes: list[str]
    tags: list[str]
    screenshots: list[dict]
    created_at: datetime
    updated_at: datetime
