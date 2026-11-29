"""Idempotent seed data for the instrument catalogue and strategy registry."""

from __future__ import annotations

import logging
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.engine import STRATEGY_LABELS
from app.config import DEFAULT_WATCHLIST
from app.models import Instrument, Strategy

logger = logging.getLogger(__name__)

_EXCHANGE = "coinbase"

def _split(symbol: str) -> tuple[str, str]:
    base, _, quote = symbol.partition("-")
    return base, quote or "USD"

async def ensure_catalogue(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    try:
        async with session_factory() as session:
            existing = set(
                (await session.scalars(select(Instrument.symbol))).all()
            )
            added = False
            for symbol in DEFAULT_WATCHLIST:
                if symbol in existing:
                    continue
                base, quote = _split(symbol)
                session.add(
                    Instrument(
                        symbol=symbol,
                        base_asset=base,
                        quote_asset=quote,
                        name=f"{base}/{quote}",
                        primary_exchange=_EXCHANGE,
                        tick_size=Decimal("0.00000001"),
                        price_precision=8,
                        quantity_precision=8,
                        min_notional=Decimal("1"),
                        is_active=True,
                    )
                )
                added = True
            if added:
                await session.commit()
    except Exception:
        logger.warning("could not seed instrument catalogue", exc_info=True)

async def ensure_strategies(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    try:
        async with session_factory() as session:
            existing = set((await session.scalars(select(Strategy.key))).all())
            added = False
            for key, label in STRATEGY_LABELS.items():
                if key in existing:
                    continue
                session.add(
                    Strategy(
                        key=key,
                        label=label,
                        description=f"{label} setup evaluated deterministically.",
                        enabled=True,
                        timeframes=["1m", "5m", "15m", "1h"],
                        min_score=65,
                        params={},
                    )
                )
                added = True
            if added:
                await session.commit()
    except Exception:
        logger.warning("could not seed strategies", exc_info=True)

async def ensure_seed_data(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await ensure_catalogue(session_factory)
    await ensure_strategies(session_factory)
