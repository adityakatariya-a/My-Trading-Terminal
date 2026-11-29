"""Performance analytics computed from closed paper trades."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models import AccountSettings, PaperTrade, PerformanceMetric
from app.timeutils import utcnow

_PERIODS = ("all", "day", "week", "month")

def _cutoff(period: str, now: datetime) -> datetime | None:
    if period == "day":
        return now - timedelta(days=1)
    if period == "week":
        return now - timedelta(days=7)
    if period == "month":
        return now - timedelta(days=30)
    return None


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def _summary(period: str, trades: list[PaperTrade], capital_minor: int) -> dict:
    closed = [t for t in trades if t.status == "closed"]
    wins = [t for t in closed if (t.realised_pnl_minor or 0) > 0]
    losses = [t for t in closed if (t.realised_pnl_minor or 0) < 0]
    gross_profit = sum(int(t.realised_pnl_minor or 0) for t in wins)
    gross_loss = -sum(int(t.realised_pnl_minor or 0) for t in losses)
    net = sum(int(t.realised_pnl_minor or 0) for t in closed)
    count = len(closed)
    win_rate = round(len(wins) / count * 100, 2) if count else 0.0
    r_values = [t.r_multiple for t in closed if t.r_multiple is not None]
    avg_win_r = (
        round(sum(t.r_multiple for t in wins if t.r_multiple is not None) / len(wins), 4)
        if wins
        else 0.0
    )
    avg_loss_r = (
        round(sum(t.r_multiple for t in losses if t.r_multiple is not None) / len(losses), 4)
        if losses
        else 0.0
    )
    profit_factor = (
        round(gross_profit / gross_loss, 4)
        if gross_loss > 0
        else (999.0 if gross_profit > 0 else 0.0)
    )
    payoff = round(avg_win_r / abs(avg_loss_r), 4) if avg_loss_r else 0.0
    return {
        "period": period,
        "trades": count,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": win_rate,
        "gross_profit_minor": gross_profit,
        "gross_loss_minor": gross_loss,
        "net_pnl_minor": net,
        "profit_factor": profit_factor,
        "expectancy_r": round(sum(r_values) / len(r_values), 4) if r_values else 0.0,
        "max_drawdown_minor": _max_drawdown(closed, capital_minor),
        "avg_win_r": avg_win_r,
        "avg_loss_r": avg_loss_r,
        "payoff": payoff,
    }

def _max_drawdown(trades: list[PaperTrade], capital_minor: int) -> int:
    equity = capital_minor
    peak = capital_minor
    worst = 0
    for trade in sorted(trades, key=lambda t: t.closed_at or t.opened_at):
        equity += int(trade.realised_pnl_minor or 0)
        peak = max(peak, equity)
        worst = max(worst, peak - equity)
    return worst


class AnalyticsService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def compute(self, user_id: uuid.UUID) -> dict:
        now = datetime.now(timezone.utc)
        async with self._session_factory() as session:
            account = await session.scalar(
                select(AccountSettings).where(AccountSettings.user_id == user_id)
            )
            capital = account.capital_minor if account else 0
            trades = list(
                (
                    await session.scalars(
                        select(PaperTrade).where(
                            PaperTrade.user_id == user_id,
                            PaperTrade.status == "closed",
                        )
                    )
                ).all()
            )

        periods = []
        for period in _PERIODS:
            cutoff = _cutoff(period, now)
            window = [
                t
                for t in trades
                if cutoff is None or (_aware(t.closed_at) or cutoff) >= cutoff
            ]
            periods.append(_summary(period, window, capital))

        ordered = sorted(trades, key=lambda t: _aware(t.closed_at or t.opened_at))
        equity = capital
        curve = []
        for trade in ordered:
            equity += int(trade.realised_pnl_minor or 0)
            curve.append(
                {"at": trade.closed_at or trade.opened_at, "equity_minor": equity}
            )

        by_strategy: dict[str, list[PaperTrade]] = {}
        for trade in trades:
            key = str(trade.strategy_id) if trade.strategy_id else "manual"
            by_strategy.setdefault(key, []).append(trade)
        breakdown = []
        for key, group in by_strategy.items():
            wins = [t for t in group if (t.realised_pnl_minor or 0) > 0]
            r_values = [t.r_multiple for t in group if t.r_multiple is not None]
            breakdown.append(
                {
                    "strategy": key,
                    "trades": len(group),
                    "wins": len(wins),
                    "win_rate": round(len(wins) / len(group) * 100, 2) if group else 0.0,
                    "net_pnl_minor": sum(int(t.realised_pnl_minor or 0) for t in group),
                    "avg_r": round(sum(r_values) / len(r_values), 4) if r_values else 0.0,
                }
            )

        return {
            "capital_minor": capital,
            "periods": periods,
            "equity_curve": curve,
            "by_strategy": breakdown,
            "as_of": now,
        }

    async def refresh_metrics(self, user_id: uuid.UUID) -> None:
        snapshot = await self.compute(user_id)
        overall = snapshot["periods"][0]
        async with self._session_factory() as session:
            session.add(
                PerformanceMetric(
                    user_id=user_id,
                    period="all",
                    as_of=snapshot["as_of"],
                    trades=overall["trades"],
                    wins=overall["wins"],
                    losses=overall["losses"],
                    win_rate=overall["win_rate"],
                    gross_profit_minor=overall["gross_profit_minor"],
                    gross_loss_minor=overall["gross_loss_minor"],
                    net_pnl_minor=overall["net_pnl_minor"],
                    profit_factor=overall["profit_factor"],
                    expectancy_r=overall["expectancy_r"],
                    max_drawdown_minor=overall["max_drawdown_minor"],
                    avg_win_r=overall["avg_win_r"],
                    avg_loss_r=overall["avg_loss_r"],
                    payload={"by_strategy": snapshot["by_strategy"]},
                )
            )
            await session.commit()

    async def latest_metrics(self, user_id: uuid.UUID) -> PerformanceMetric | None:
        async with self._session_factory() as session:
            return await session.scalar(
                select(PerformanceMetric)
                .where(PerformanceMetric.user_id == user_id)
                .order_by(desc(PerformanceMetric.as_of))
                .limit(1)
            )

    async def all_user_ids(self) -> list[uuid.UUID]:
        async with self._session_factory() as session:
            rows = await session.scalars(
                select(PaperTrade.user_id)
                .where(PaperTrade.status == "closed")
                .distinct()
            )
            return list(rows.all())
