"""Adapters that translate persisted account/instrument rows into the pure
risk-engine inputs. Kept separate so both the paper service and the risk API
build identical inputs — the engine must never see two different worlds.
"""

from __future__ import annotations

import uuid
from datetime import timedelta, timezone
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.risk_engine import AccountRiskConfig, AccountState, InstrumentSpec
from app.config import Settings
from app.models import AccountSettings, Instrument, PaperTrade
from app.timeutils import utcnow


def quote_to_account_fx(
    settings: Settings, symbol: str, base_currency: str
) -> Decimal:
    """FX multiplier that converts the pair's quote currency into the account's."""
    quote = symbol.partition("-")[2] or "USD"
    if quote == base_currency:
        return Decimal("1")
    if quote in {"USD", "USDT", "USDC"}:
        return Decimal(repr(settings.fx_usd_inr))
    return Decimal("1")


def account_config(
    settings: Settings, account: AccountSettings, fx: Decimal
) -> AccountRiskConfig:
    capital_minor = Decimal(account.capital_minor or 0)
    capital = capital_minor / Decimal("100")

    def pct(limit_minor: int) -> Decimal:
        if capital_minor <= 0:
            return Decimal("0")
        return Decimal(limit_minor or 0) / capital_minor * Decimal("100")

    return AccountRiskConfig(
        capital=capital,
        currency=account.base_currency,
        risk_per_trade_pct=Decimal(account.risk_per_trade_bps) / Decimal("100"),
        daily_loss_limit_pct=pct(account.daily_loss_limit_minor),
        weekly_loss_limit_pct=pct(account.weekly_loss_limit_minor),
        max_open_positions=account.max_positions,
        max_portfolio_exposure_pct=Decimal(repr(account.max_portfolio_exposure_pct)),
        max_consecutive_losses=account.max_consecutive_losses,
        min_rr=Decimal(repr(account.min_rr)),
        max_spread_bps=Decimal(repr(account.max_spread_bps)),
        quote_to_account_fx=fx,
        kill_switch=account.kill_switch,
    )


async def instrument_spec(
    session: AsyncSession,
    symbol: str,
    account: AccountSettings,
    fx: Decimal,
    settings: Settings,
) -> InstrumentSpec:
    instrument = await session.scalar(
        select(Instrument).where(Instrument.symbol == symbol)
    )
    if instrument is not None:
        tick = Decimal(instrument.tick_size)
        precision = int(instrument.quantity_precision)
        min_notional = Decimal(instrument.min_notional) * fx
    else:
        tick = Decimal("0.00000001")
        precision = 8
        min_notional = Decimal("0")
    return InstrumentSpec(
        symbol=symbol,
        tick_size=tick,
        quantity_precision=precision,
        contract_multiplier=Decimal("1"),
        lot_size=Decimal(1).scaleb(-precision),
        min_quantity=Decimal("0"),
        min_notional=min_notional,
        max_leverage=Decimal(account.max_leverage_bps) / Decimal("10000"),
        margin_rate=Decimal("1"),
        taker_fee_bps=Decimal(repr(settings.taker_fee_bps)),
        slippage_bps=Decimal(repr(settings.slippage_bps)),
    )


async def account_state(
    session: AsyncSession, user_id: uuid.UUID, fx: Decimal
) -> AccountState:
    open_trades = list(
        (
            await session.scalars(
                select(PaperTrade).where(
                    PaperTrade.user_id == user_id,
                    PaperTrade.status == "open",
                )
            )
        ).all()
    )
    open_notional = sum(
        (Decimal(trade.size) * Decimal(trade.entry_price) * fx for trade in open_trades),
        Decimal("0"),
    )
    closed = list(
        (
            await session.scalars(
                select(PaperTrade)
                .where(
                    PaperTrade.user_id == user_id,
                    PaperTrade.status == "closed",
                )
                .order_by(desc(PaperTrade.closed_at))
            )
        ).all()
    )
    now = utcnow()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=day_start.weekday())
    today = Decimal("0")
    week = Decimal("0")
    consecutive = 0
    streak_open = True
    for trade in closed:
        pnl = Decimal(trade.realised_pnl_minor or 0) / Decimal("100")
        if streak_open:
            if pnl < 0:
                consecutive += 1
            else:
                streak_open = False
        closed_at = trade.closed_at
        if closed_at is None:
            continue
        if closed_at.tzinfo is None:
            closed_at = closed_at.replace(tzinfo=timezone.utc)
        if closed_at >= day_start:
            today += pnl
        if closed_at >= week_start:
            week += pnl
    return AccountState(
        open_positions=len(open_trades),
        open_notional=open_notional,
        realised_pnl_today=today,
        realised_pnl_week=week,
        consecutive_losses=consecutive,
    )


async def require_account(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> AccountSettings:
    account = await session.scalar(
        select(AccountSettings).where(AccountSettings.user_id == user_id)
    )
    if account is not None:
        return account
    account = AccountSettings(
        user_id=user_id,
        capital_minor=settings.default_capital_minor,
        risk_per_trade_bps=settings.default_risk_per_trade_bps,
        daily_loss_limit_minor=settings.default_daily_loss_limit_minor,
        weekly_loss_limit_minor=settings.default_weekly_loss_limit_minor,
        max_positions=settings.default_max_positions,
        max_consecutive_losses=settings.default_max_consecutive_losses,
        max_portfolio_exposure_pct=settings.default_max_portfolio_exposure_pct,
        min_rr=settings.default_min_rr,
        max_spread_bps=settings.default_max_spread_bps,
        min_net_edge_bps=settings.default_min_net_edge_bps,
        min_score=settings.default_min_score,
    )
    session.add(account)
    await session.flush()
    return account
