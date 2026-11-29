from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Period = Literal["all", "day", "week", "month"]


class PeriodSummary(BaseModel):
    period: Period
    trades: int
    wins: int
    losses: int
    win_rate: float
    gross_profit_minor: int
    gross_loss_minor: int
    net_pnl_minor: int
    profit_factor: float
    expectancy_r: float
    max_drawdown_minor: int
    avg_win_r: float
    avg_loss_r: float
    payoff: float


class EquityPoint(BaseModel):
    at: datetime
    equity_minor: int


class StrategyBreakdown(BaseModel):
    strategy: str
    trades: int
    wins: int
    win_rate: float
    net_pnl_minor: int
    avg_r: float


class AnalyticsRead(BaseModel):
    capital_minor: int
    periods: list[PeriodSummary]
    equity_curve: list[EquityPoint]
    by_strategy: list[StrategyBreakdown]
    as_of: datetime
