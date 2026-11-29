"""Deterministic position sizing, trade validation and exposure.

All numbers here are computed from the account configuration and the supplied
prices only. Nothing in this module calls an LLM or guesses.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.models import AccountSettings, PaperTrade
from app.schemas import PositionSizeRequest, RiskValidationRequest
from app.timeutils import utcnow


def _to_minor(value_usd: float, fx: float) -> int:
    return int(round(value_usd * fx * 100))


class RiskService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    def position_size(
        self, account: AccountSettings, request: PositionSizeRequest
    ) -> dict:
        capital_minor = (
            request.capital_minor
            if request.capital_minor is not None
            else account.capital_minor
        )
        bps = (
            request.risk_per_trade_bps
            if request.risk_per_trade_bps is not None
            else account.risk_per_trade_bps
        )
        risk_amount_minor = capital_minor * bps // 10_000
        stop_distance = abs(request.entry - request.stop)
        fx = self._settings.fx_usd_inr
        units = (
            (risk_amount_minor / 100) / (stop_distance * fx)
            if stop_distance > 0 and fx > 0
            else 0.0
        )
        units = round(units, 8)
        notional_minor = _to_minor(units * request.entry, fx)
        fees_minor = int(
            round(notional_minor * 2 * self._settings.taker_fee_bps / 10_000)
        )
        total_risk_minor = risk_amount_minor + fees_minor
        return {
            "symbol": request.symbol,
            "direction": request.direction,
            "entry": request.entry,
            "stop": request.stop,
            "stop_distance": round(stop_distance, 10),
            "capital_minor": capital_minor,
            "risk_per_trade_bps": bps,
            "risk_amount_minor": risk_amount_minor,
            "size": units,
            "notional_minor": notional_minor,
            "fees_minor": fees_minor,
            "total_risk_minor": total_risk_minor,
            "risk_pct_of_capital": (
                round(total_risk_minor / capital_minor * 100, 4)
                if capital_minor
                else 0.0
            ),
        }

    async def validate(
        self,
        user_id: uuid.UUID,
        account: AccountSettings,
        request: RiskValidationRequest,
    ) -> dict:
        violations: list[dict[str, str]] = []

        def fail(code: str, detail: str) -> None:
            violations.append({"code": code, "detail": detail})

        if account.kill_switch:
            fail("KILL_SWITCH", "The account kill switch is engaged.")

        if request.direction == "long" and request.stop >= request.entry:
            fail("STOP_SIDE", "A long stop must be below the entry.")
        if request.direction == "short" and request.stop <= request.entry:
            fail("STOP_SIDE", "A short stop must be above the entry.")

        if request.score < account.min_score:
            fail(
                "SCORE_BELOW_MIN",
                f"Score {request.score} is below the {account.min_score} minimum.",
            )
        if request.net_edge_bps < account.min_net_edge_bps:
            fail(
                "EDGE_BELOW_COSTS",
                f"Net edge {request.net_edge_bps:.1f} bps is below the "
                f"{account.min_net_edge_bps:.1f} bps minimum.",
            )
        if request.spread_bps > account.max_spread_bps:
            fail(
                "SPREAD_TOO_WIDE",
                f"Spread {request.spread_bps:.2f} bps exceeds the "
                f"{account.max_spread_bps:.2f} bps cap.",
            )
        if request.rr is not None and request.rr < account.min_rr:
            fail(
                "RR_BELOW_MIN",
                f"Reward {request.rr:.2f}R is below the {account.min_rr:.2f}R minimum.",
            )

        fx = self._settings.fx_usd_inr
        stop_distance = abs(request.entry - request.stop)
        risk_minor = _to_minor(request.size * stop_distance, fx)
        risk_limit_minor = account.capital_minor * account.risk_per_trade_bps // 10_000
        if risk_minor > risk_limit_minor:
            fail(
                "RISK_ABOVE_LIMIT",
                f"Trade risk {risk_minor} minor units exceeds the per-trade "
                f"limit of {risk_limit_minor}.",
            )

        notional_minor = _to_minor(request.size * request.entry, fx)
        max_notional = account.capital_minor * account.max_leverage_bps // 10_000
        if notional_minor > max_notional:
            fail(
                "LEVERAGE_EXCEEDED",
                f"Notional {notional_minor} exceeds the maximum "
                f"{max_notional} for this account.",
            )

        counts = await self._position_counts(user_id)
        if counts["total"] >= account.max_positions:
            fail(
                "MAX_POSITIONS",
                f"Already holding {counts['total']} of {account.max_positions} "
                "allowed positions.",
            )
        symbol_count = counts["by_symbol"].get(request.symbol.upper(), 0)
        if symbol_count >= account.max_symbol_positions:
            fail(
                "MAX_SYMBOL_POSITIONS",
                f"Already holding {symbol_count} position(s) in {request.symbol}.",
            )

        return {
            "approved": not violations,
            "violations": violations,
            "risk_amount_minor": risk_minor,
            "risk_pct_of_capital": (
                round(risk_minor / account.capital_minor * 100, 4)
                if account.capital_minor
                else 0.0
            ),
            "position_count": counts["total"],
            "symbol_position_count": symbol_count,
            "kill_switch": account.kill_switch,
            "assessed_at": utcnow(),
        }

    async def exposure(self, user_id: uuid.UUID, account: AccountSettings) -> dict:
        fx = self._settings.fx_usd_inr
        async with self._session_factory() as session:
            trades = list(
                (
                    await session.scalars(
                        select(PaperTrade).where(
                            PaperTrade.user_id == user_id,
                            PaperTrade.status == "open",
                        )
                    )
                ).all()
            )
        buckets: dict[str, dict] = {}
        exposure_minor = 0
        open_risk_minor = 0
        for trade in trades:
            notional = _to_minor(float(trade.size) * float(trade.entry_price), fx)
            risk = _to_minor(
                float(trade.size) * abs(float(trade.entry_price) - float(trade.stop)), fx
            )
            exposure_minor += notional
            open_risk_minor += risk
            bucket = buckets.setdefault(
                trade.symbol,
                {"symbol": trade.symbol, "positions": 0, "notional_minor": 0, "open_risk_minor": 0},
            )
            bucket["positions"] += 1
            bucket["notional_minor"] += notional
            bucket["open_risk_minor"] += risk
        capital = account.capital_minor or 0
        return {
            "capital_minor": capital,
            "exposure_minor": exposure_minor,
            "open_risk_minor": open_risk_minor,
            "exposure_pct": round(exposure_minor / capital * 100, 4) if capital else 0.0,
            "open_risk_pct": round(open_risk_minor / capital * 100, 4) if capital else 0.0,
            "open_positions": len(trades),
            "max_positions": account.max_positions,
            "by_symbol": sorted(
                buckets.values(), key=lambda item: item["notional_minor"], reverse=True
            ),
            "as_of": datetime.now(timezone.utc),
        }

    async def _position_counts(self, user_id: uuid.UUID) -> dict:
        async with self._session_factory() as session:
            trades = list(
                (
                    await session.scalars(
                        select(PaperTrade).where(
                            PaperTrade.user_id == user_id,
                            PaperTrade.status == "open",
                        )
                    )
                ).all()
            )
        by_symbol: dict[str, int] = {}
        for trade in trades:
            by_symbol[trade.symbol] = by_symbol.get(trade.symbol, 0) + 1
        return {"total": len(trades), "by_symbol": by_symbol}
