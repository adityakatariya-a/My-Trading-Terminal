"""Trade signal creation and lifecycle."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.errors import Conflict, InvalidRequest, NotFound
from app.models import AnalysisResult, Instrument, TradeSignal
from app.schemas import SignalCreate, SignalStatusUpdate
from app.timeutils import utcnow


class SignalService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def create(self, user_id: uuid.UUID, payload: SignalCreate) -> TradeSignal:
        if payload.analysis_id is not None:
            return await self._create_from_analysis(user_id, payload)
        return await self._create_explicit(user_id, payload)

    async def _create_from_analysis(
        self, user_id: uuid.UUID, payload: SignalCreate
    ) -> TradeSignal:
        async with self._session_factory() as session:
            analysis = await session.scalar(
                select(AnalysisResult).where(
                    AnalysisResult.id == payload.analysis_id,
                    AnalysisResult.user_id == user_id,
                )
            )
            if analysis is None:
                raise NotFound("Analysis result not found.")
            setup = analysis.setup
            if not setup:
                raise Conflict("This analysis produced no trade setup.")
            take_profits = setup["take_profits"]
            expires_at = setup.get("expires_at")
            if isinstance(expires_at, str):
                expires_at = datetime.fromisoformat(expires_at)
            if not isinstance(expires_at, datetime):
                expires_at = utcnow() + timedelta(minutes=30)
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            signal = TradeSignal(
                user_id=user_id,
                instrument_id=analysis.instrument_id,
                analysis_id=analysis.id,
                strategy_id=analysis.strategy_id,
                symbol=analysis.symbol,
                exchange=await self._exchange(session, analysis.symbol),
                direction=setup["direction"],
                timeframe=analysis.timeframe,
                entry=Decimal(str(setup["entry"])),
                stop=Decimal(str(setup["stop"])),
                take_profit_1=Decimal(str(take_profits[0]["price"])),
                take_profit_2=Decimal(str(take_profits[1]["price"])),
                take_profit_3=Decimal(str(take_profits[2]["price"])),
                size=Decimal(str(setup["size"])),
                score=int(setup["score"]),
                net_edge_bps=float(setup["net_edge_bps"]),
                cost_bps=float(setup["cost_bps"]),
                status="active",
                invalidation=setup["invalidation"],
                expires_at=expires_at,
            )
            session.add(signal)
            await session.commit()
            return signal

    async def _create_explicit(
        self, user_id: uuid.UUID, payload: SignalCreate
    ) -> TradeSignal:
        assert payload.symbol and payload.direction and payload.timeframe
        async with self._session_factory() as session:
            signal = TradeSignal(
                user_id=user_id,
                instrument_id=await self._instrument_id(session, payload.symbol),
                symbol=payload.symbol.upper(),
                exchange=await self._exchange(session, payload.symbol),
                direction=payload.direction,
                timeframe=payload.timeframe,
                entry=Decimal(str(payload.entry)),
                stop=Decimal(str(payload.stop)),
                take_profit_1=Decimal(str(payload.take_profit_1)),
                take_profit_2=Decimal(str(payload.take_profit_2)),
                take_profit_3=Decimal(str(payload.take_profit_3)),
                size=Decimal(str(payload.size)),
                score=int(payload.score or 0),
                net_edge_bps=float(payload.net_edge_bps or 0),
                cost_bps=float(payload.cost_bps or 0),
                status="active",
                invalidation=payload.invalidation or "Manual invalidation level.",
                expires_at=utcnow() + timedelta(minutes=payload.expires_in_minutes),
            )
            if payload.direction == "long" and signal.stop >= signal.entry:
                raise InvalidRequest("A long stop must be below the entry.")
            if payload.direction == "short" and signal.stop <= signal.entry:
                raise InvalidRequest("A short stop must be above the entry.")
            session.add(signal)
            await session.commit()
            return signal

    async def list(
        self,
        user_id: uuid.UUID,
        *,
        status: str | None = None,
        symbol: str | None = None,
        limit: int = 50,
    ) -> list[TradeSignal]:
        async with self._session_factory() as session:
            stmt = (
                select(TradeSignal)
                .where(TradeSignal.user_id == user_id)
                .order_by(desc(TradeSignal.created_at))
                .limit(limit)
            )
            if status:
                stmt = stmt.where(TradeSignal.status == status)
            if symbol:
                stmt = stmt.where(TradeSignal.symbol == symbol.upper())
            return list((await session.scalars(stmt)).all())

    async def get(self, user_id: uuid.UUID, signal_id: uuid.UUID) -> TradeSignal:
        async with self._session_factory() as session:
            signal = await session.scalar(
                select(TradeSignal).where(
                    TradeSignal.id == signal_id, TradeSignal.user_id == user_id
                )
            )
            if signal is None:
                raise NotFound("Signal not found.")
            return signal

    async def update_status(
        self, user_id: uuid.UUID, signal_id: uuid.UUID, payload: SignalStatusUpdate
    ) -> TradeSignal:
        async with self._session_factory() as session:
            signal = await session.scalar(
                select(TradeSignal).where(
                    TradeSignal.id == signal_id, TradeSignal.user_id == user_id
                )
            )
            if signal is None:
                raise NotFound("Signal not found.")
            signal.status = payload.status
            if payload.reason:
                signal.invalidation = payload.reason[:255]
            signal.updated_at = utcnow()
            await session.commit()
            return signal

    async def _exchange(self, session: AsyncSession, symbol: str) -> str:
        exchange = await session.scalar(
            select(Instrument.primary_exchange).where(Instrument.symbol == symbol.upper())
        )
        return exchange or "coinbase"

    async def _instrument_id(
        self, session: AsyncSession, symbol: str
    ) -> uuid.UUID | None:
        return await session.scalar(
            select(Instrument.id).where(Instrument.symbol == symbol.upper())
        )
