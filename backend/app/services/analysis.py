"""Runs the deterministic analysis engine over verified candles and stores it."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.engine import (
    INDICATOR_SET_VERSION,
    GateConfig,
    RiskContext,
    analyse,
)
from app.analysis.indicators import Bar
from app.config import APP_VERSION, Settings
from app.errors import InsufficientData, MarketDataUnavailable, NotFound
from app.models import AccountSettings, AnalysisResult, Strategy
from app.schemas import AnalysisRequest
from app.services.accounts import AccountService
from app.services.market_data import MarketDataService


@dataclass(frozen=True)
class AnalysisRecord:
    result: AnalysisResult
    setup: dict | None


class AnalysisService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
        market_service: MarketDataService,
        account_service: AccountService,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings
        self._market = market_service
        self._accounts = account_service

    async def run(self, user_id: uuid.UUID, payload: AnalysisRequest) -> AnalysisRecord:
        account = await self._accounts.get(user_id)
        limit = max(payload.limit, 80)
        series = await self._market.get_candles(
            payload.symbol, payload.timeframe, limit
        )
        if len(series.candles) < 60:
            raise InsufficientData(
                f"Only {len(series.candles)} candles available; 60 are required."
            )

        spread_bps = 0.0
        try:
            quote = await self._market.get_ticker(payload.symbol)
            spread_bps = quote.spread_bps
        except MarketDataUnavailable:
            spread_bps = 0.0

        bars = [
            Bar(
                open=candle.open,
                high=candle.high,
                low=candle.low,
                close=candle.close,
                volume=candle.volume,
            )
            for candle in series.candles
        ]
        gates = GateConfig(
            fee_bps=self._settings.taker_fee_bps,
            slippage_bps=self._settings.slippage_bps,
            min_score=account.min_score,
            min_net_edge_bps=account.min_net_edge_bps,
            min_rr=account.min_rr,
            max_spread_bps=account.max_spread_bps,
        )
        outcome = analyse(
            symbol=series.symbol,
            timeframe=series.timeframe,
            bars=bars,
            provider=series.provider,
            data_status=series.data_status.value,
            spread_bps=spread_bps,
            gates=gates,
            risk=RiskContext(
                capital_minor=account.capital_minor,
                risk_per_trade_bps=account.risk_per_trade_bps,
                fx_usd_inr=self._settings.fx_usd_inr,
            ),
            strategy_key=payload.strategy_key,
            as_of=series.fetched_at,
        )

        strategy_id = await self._strategy_id(
            outcome.setup["strategy"] if outcome.setup else None
        )
        result = AnalysisResult(
            user_id=user_id,
            instrument_id=await self._instrument_id(series.symbol),
            strategy_id=strategy_id,
            symbol=series.symbol,
            timeframe=series.timeframe,
            decision=outcome.decision,
            score=outcome.score,
            reference_price=Decimal(str(outcome.reference_price)),
            indicators=outcome.indicators,
            structure=outcome.structure,
            levels=outcome.levels,
            setup=outcome.setup,
            no_trade_reasons=outcome.no_trade_reasons,
            provider=series.provider,
            data_status=series.data_status.value,
            data_snapshot_hash=outcome.data_snapshot_hash,
            engine_version=APP_VERSION,
            indicator_set_version=INDICATOR_SET_VERSION,
            as_of=outcome.as_of,
        )
        async with self._session_factory() as session:
            session.add(result)
            await session.commit()
        return AnalysisRecord(result=result, setup=outcome.setup)

    async def get(self, user_id: uuid.UUID, analysis_id: uuid.UUID) -> AnalysisRecord:
        async with self._session_factory() as session:
            result = await session.scalar(
                select(AnalysisResult).where(
                    AnalysisResult.id == analysis_id,
                    AnalysisResult.user_id == user_id,
                )
            )
            if result is None:
                raise NotFound("Analysis result not found.")
            return AnalysisRecord(result=result, setup=result.setup)

    async def history(
        self,
        user_id: uuid.UUID,
        *,
        symbol: str | None = None,
        limit: int = 50,
    ) -> list[AnalysisResult]:
        async with self._session_factory() as session:
            stmt = (
                select(AnalysisResult)
                .where(AnalysisResult.user_id == user_id)
                .order_by(desc(AnalysisResult.created_at))
                .limit(limit)
            )
            if symbol:
                stmt = stmt.where(AnalysisResult.symbol == symbol.upper())
            return list((await session.scalars(stmt)).all())

    async def _strategy_id(self, key: str | None) -> uuid.UUID | None:
        if not key:
            return None
        async with self._session_factory() as session:
            return await session.scalar(
                select(Strategy.id).where(Strategy.key == key)
            )

    async def _instrument_id(self, symbol: str) -> uuid.UUID | None:
        from app.models import Instrument

        async with self._session_factory() as session:
            return await session.scalar(
                select(Instrument.id).where(Instrument.symbol == symbol)
            )
