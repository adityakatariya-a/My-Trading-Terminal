"""Instrument catalogue, snapshots and stored candles."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.errors import NotFound
from app.models import Instrument, MarketCandle, MarketSnapshot
from app.schemas import TIMEFRAMES, Candle, CandleListRead, DataStatus
from app.services.market_data import MarketDataService


class InstrumentService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        market_service: MarketDataService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._market = market_service

    async def list(self, *, search: str | None = None, active_only: bool = True):
        async with self._session_factory() as session:
            stmt = select(Instrument).order_by(Instrument.symbol)
            if active_only:
                stmt = stmt.where(Instrument.is_active.is_(True))
            if search:
                term = f"%{search.strip().upper()}%"
                stmt = stmt.where(
                    Instrument.symbol.ilike(term)
                    | Instrument.base_asset.ilike(term)
                    | Instrument.name.ilike(term)
                )
            return list((await session.scalars(stmt)).all())

    async def get_by_symbol(self, symbol: str) -> Instrument:
        async with self._session_factory() as session:
            instrument = await session.scalar(
                select(Instrument).where(Instrument.symbol == symbol.upper())
            )
            if instrument is None:
                raise NotFound(f"Unknown instrument {symbol.upper()}.")
            return instrument

    async def refresh_snapshot(self, symbol: str) -> MarketSnapshot:
        symbol = symbol.upper()
        quote = await self._market.get_ticker(symbol)
        instrument_id = await self._instrument_id(symbol)
        snapshot = MarketSnapshot(
            instrument_id=instrument_id,
            symbol=symbol,
            provider=quote.provider,
            data_status=quote.data_status.value,
            bid=Decimal(str(quote.bid)),
            ask=Decimal(str(quote.ask)),
            last=Decimal(str(quote.last)),
            volume_24h=(
                Decimal(str(quote.volume_24h)) if quote.volume_24h is not None else None
            ),
            spread=Decimal(str(quote.spread)),
            spread_bps=Decimal(str(quote.spread_bps)),
            fetched_at=quote.fetched_at,
        )
        async with self._session_factory() as session:
            session.add(snapshot)
            await session.commit()
            return snapshot

    async def latest_snapshots(self, symbols: list[str] | None = None):
        async with self._session_factory() as session:
            stmt = select(MarketSnapshot).order_by(
                MarketSnapshot.symbol, desc(MarketSnapshot.fetched_at)
            )
            if symbols:
                stmt = stmt.where(
                    MarketSnapshot.symbol.in_([s.upper() for s in symbols])
                )
            rows = list((await session.scalars(stmt)).all())
        latest: dict[str, MarketSnapshot] = {}
        for row in rows:
            latest.setdefault(row.symbol, row)
        return list(latest.values())

    async def candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> CandleListRead:
        symbol = symbol.upper()
        if timeframe not in TIMEFRAMES:
            raise NotFound(f"Unsupported timeframe {timeframe}.")
        timeframe_seconds = TIMEFRAMES[timeframe]
        stored = await self._stored_candles(symbol, timeframe_seconds, limit)
        if len(stored) >= min(limit, 60):
            return CandleListRead(
                symbol=symbol,
                timeframe=timeframe,
                timeframe_seconds=timeframe_seconds,
                provider="stored",
                data_status=self._status(stored, timeframe_seconds),
                candles=stored,
                source="db",
            )
        series = await self._market.get_candles(symbol, timeframe, limit)
        return CandleListRead(
            symbol=series.symbol,
            timeframe=series.timeframe,
            timeframe_seconds=series.timeframe_seconds,
            provider=series.provider,
            data_status=series.data_status,
            candles=series.candles,
            source="engine",
        )

    async def _stored_candles(
        self, symbol: str, timeframe_seconds: int, limit: int
    ) -> list[Candle]:
        async with self._session_factory() as session:
            rows = list(
                (
                    await session.scalars(
                        select(MarketCandle)
                        .where(
                            MarketCandle.symbol == symbol,
                            MarketCandle.timeframe_seconds == timeframe_seconds,
                        )
                        .order_by(desc(MarketCandle.open_time))
                        .limit(limit)
                    )
                ).all()
            )
        rows.reverse()
        return [
            Candle(
                open_time=row.open_time,
                open=float(row.open),
                high=float(row.high),
                low=float(row.low),
                close=float(row.close),
                volume=float(row.volume),
                is_final=row.is_final,
            )
            for row in rows
        ]

    async def _instrument_id(self, symbol: str) -> uuid.UUID | None:
        async with self._session_factory() as session:
            return await session.scalar(
                select(Instrument.id).where(Instrument.symbol == symbol)
            )

    def _status(
        self, candles: list[Candle], timeframe_seconds: int
    ) -> DataStatus:
        if not candles:
            return DataStatus.UNAVAILABLE
        age = (datetime.now(timezone.utc) - candles[-1].open_time).total_seconds()
        return (
            DataStatus.LIVE
            if age <= max(timeframe_seconds * 2, 120)
            else DataStatus.DELAYED
        )
