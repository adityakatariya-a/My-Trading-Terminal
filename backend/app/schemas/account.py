from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CapitalRead(BaseModel):
    capital_minor: int
    currency: str
    version: int
    updated_at: datetime


class CapitalUpdate(BaseModel):
    capital_minor: int = Field(
        ge=0, le=10_000_000_000_000, description="Account capital in minor units"
    )


class AccountSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    base_currency: str
    display_currency: str
    timezone: str
    capital_minor: int
    risk_per_trade_bps: int
    daily_loss_limit_minor: int
    weekly_loss_limit_minor: int
    max_positions: int
    max_symbol_positions: int
    max_leverage_bps: int
    max_portfolio_exposure_pct: float
    max_consecutive_losses: int
    min_rr: float
    max_spread_bps: float
    min_net_edge_bps: float
    min_score: int
    kill_switch: bool
    version: int
    created_at: datetime
    updated_at: datetime


class AccountSettingsUpdate(BaseModel):
    """Partial update. Only the supplied fields change; ``version`` increments."""

    base_currency: str | None = Field(default=None, min_length=3, max_length=3)
    display_currency: str | None = Field(default=None, min_length=3, max_length=3)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    risk_per_trade_bps: int | None = Field(default=None, ge=1, le=1000)
    daily_loss_limit_minor: int | None = Field(default=None, ge=0)
    weekly_loss_limit_minor: int | None = Field(default=None, ge=0)
    max_positions: int | None = Field(default=None, ge=1, le=50)
    max_symbol_positions: int | None = Field(default=None, ge=1, le=50)
    max_leverage_bps: int | None = Field(default=None, ge=0, le=100_000)
    max_portfolio_exposure_pct: float | None = Field(default=None, ge=0, le=1000)
    max_consecutive_losses: int | None = Field(default=None, ge=1, le=100)
    min_rr: float | None = Field(default=None, gt=0, le=100)
    max_spread_bps: float | None = Field(default=None, ge=0, le=1000)
    min_net_edge_bps: float | None = Field(default=None, ge=0, le=10_000)
    min_score: int | None = Field(default=None, ge=0, le=100)
    kill_switch: bool | None = None
