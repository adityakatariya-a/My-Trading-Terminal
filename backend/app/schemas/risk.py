from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, model_validator

Direction = Literal["long", "short"]


class PositionSizeRequest(BaseModel):
    symbol: str | None = Field(default=None, max_length=32)
    direction: Direction
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    capital_minor: int | None = Field(default=None, ge=0)
    risk_per_trade_bps: int | None = Field(default=None, ge=1, le=1000)

    @model_validator(mode="after")
    def _stop_side(self) -> "PositionSizeRequest":
        if self.direction == "long" and self.stop >= self.entry:
            raise ValueError("a long stop must be below the entry")
        if self.direction == "short" and self.stop <= self.entry:
            raise ValueError("a short stop must be above the entry")
        return self


class PositionSizeRead(BaseModel):
    symbol: str | None
    direction: Direction
    entry: float
    stop: float
    stop_distance: float
    capital_minor: int
    risk_per_trade_bps: int
    risk_amount_minor: int
    size: float
    notional_minor: int
    fees_minor: int
    total_risk_minor: int
    risk_pct_of_capital: float


class RiskValidationRequest(BaseModel):
    """Validate a hypothetical trade against the configured risk limits."""

    signal_id: uuid.UUID | None = None
    symbol: str = Field(min_length=3, max_length=32)
    direction: Direction
    entry: float = Field(gt=0)
    stop: float = Field(gt=0)
    size: float = Field(gt=0)
    score: int = Field(default=0, ge=0, le=100)
    net_edge_bps: float = Field(default=0.0, ge=0)
    spread_bps: float = Field(default=0.0, ge=0)
    rr: float | None = Field(default=None, ge=0)


class Violation(BaseModel):
    code: str
    detail: str


class RiskValidationRead(BaseModel):
    approved: bool
    violations: list[Violation]
    risk_amount_minor: int
    risk_pct_of_capital: float
    position_count: int
    symbol_position_count: int
    kill_switch: bool
    assessed_at: datetime


class ExposureBucket(BaseModel):
    symbol: str
    positions: int
    notional_minor: int
    open_risk_minor: int


class ExposureRead(BaseModel):
    capital_minor: int
    exposure_minor: int
    open_risk_minor: int
    exposure_pct: float
    open_risk_pct: float
    open_positions: int
    max_positions: int
    by_symbol: list[ExposureBucket]
    as_of: datetime


class RiskEvaluateRequest(BaseModel):
    """Run the full deterministic risk engine on a hypothetical setup.

    Unlike ``/risk/validate`` this returns a complete trade plan (stop, three
    targets, sizing, fees, margin, R:R) or an explicit rejection with every
    reason code. The LLM has no influence over this result.
    """

    symbol: str = Field(min_length=3, max_length=32)
    direction: Direction
    entry: float = Field(gt=0)
    stop: float | None = Field(default=None, gt=0)
    size: float | None = Field(default=None, gt=0)
    take_profit_1: float | None = Field(default=None, gt=0)
    take_profit_2: float | None = Field(default=None, gt=0)
    take_profit_3: float | None = Field(default=None, gt=0)
    spread_bps: float = Field(default=0.0, ge=0)
    data_age_seconds: float | None = Field(default=None, ge=0)
    max_data_age_seconds: float = Field(default=60.0, gt=0)
    use_structure_stop: bool = True
    risk_basis: Literal["costs", "price"] = "costs"
    swing_high: float | None = Field(default=None, gt=0)
    swing_low: float | None = Field(default=None, gt=0)
    atr: float | None = Field(default=None, gt=0)
    strategy_invalidation: float | None = Field(default=None, gt=0)
    support: float | None = Field(default=None, gt=0)
    resistance: float | None = Field(default=None, gt=0)
