from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import DEFAULT_WATCHLIST, Settings
from app.errors import (
    MarketDataUnavailable,
    ProviderError,
    UnsupportedSymbol,
    UnsupportedTimeframe,
)
from app.models import DataQualityEvent, MarketCandle, ProviderHealth
from app.providers.base import (
    MarketDataProvider,
    ProviderTicker,
    is_valid_symbol,
    normalize_symbol,
)
from app.schemas import (
    TIMEFRAMES,
    Candle,
    CandleSeries,
    DataStatus,
    ProviderState,
    ProviderStatus,
    TickerQuote,
)
from app.services.cache import Cache
from app.timeutils import utcnow

logger = logging.getLogger(__name__)


class MarketDataService:
    """Fetches verified market data with explicit provenance.

    Order of operations for every request:
    1. Serve a fresh cached payload when available.
    2. Try providers in priority order, skipping unsupported timeframes.
    3. Validate every candle before it is returned or stored.
    4. Fail over on errors or stale series.
    5. Raise MarketDataUnavailable rather than inventing data.
    """

    def __init__(
        self,
        *,
        providers: Sequence[MarketDataProvider],
        cache: Cache,
        settings: Settings,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        if not providers:
            raise ValueError("at least one market data provider is required")
        self._providers = list(providers)
        self._cache = cache
        self._settings = settings
        self._session_factory = session_factory
        self._clock = clock

    @property
    def provider_names(self) -> list[str]:
        return [provider.name for provider in self._providers]

    def watchlist(self) -> list[str]:
        return list(DEFAULT_WATCHLIST)

    async def get_candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> CandleSeries:
        symbol = self._validated_symbol(symbol)
        if timeframe not in TIMEFRAMES:
            raise UnsupportedTimeframe(
                details={"supported": sorted(TIMEFRAMES)}
            )
        limit = max(20, min(int(limit), self._settings.market_max_candles))
        timeframe_seconds = TIMEFRAMES[timeframe]
        cache_key = f"v1:candles:{symbol}:{timeframe}:{limit}"

        hit = await self._cache_get(cache_key)
        if hit is not None:
            try:
                cached = CandleSeries.model_validate(hit.payload)
            except ValueError:
                logger.warning("discarding unreadable candle cache entry %s", cache_key)
            else:
                return cached.model_copy(
                    update={
                        "cached": True,
                        "cache_age_seconds": round(hit.age_seconds, 1),
                        "data_status": self._derive_status(
                            cached.candles, timeframe_seconds
                        ),
                    }
                )

        attempts: list[dict[str, str]] = []
        for provider in self._providers:
            if timeframe not in provider.supported_timeframes:
                attempts.append(
                    {
                        "provider": provider.name,
                        "error": f"timeframe {timeframe} unsupported",
                    }
                )
                continue

            started = asyncio.get_running_loop().time()
            try:
                raw = await provider.fetch_candles(symbol, timeframe, limit)
            except ProviderError as exc:
                await self._record_failure(provider.name, exc.message, _elapsed_ms(started))
                attempts.append({"provider": provider.name, "error": exc.message})
                continue
            except Exception as exc:  # defensive: adapter bug must not leak
                logger.exception("unexpected provider failure: %s", provider.name)
                await self._record_failure(provider.name, str(exc), _elapsed_ms(started))
                attempts.append({"provider": provider.name, "error": "unexpected error"})
                continue

            latency_ms = _elapsed_ms(started)
            try:
                candles, warnings = self._validate_candles(
                    raw, timeframe_seconds, limit
                )
                self._assert_fresh(candles, timeframe_seconds, provider.name)
            except ProviderError as exc:
                await self._record_failure(provider.name, exc.message, latency_ms)
                attempts.append({"provider": provider.name, "error": exc.message})
                continue

            series = CandleSeries(
                symbol=symbol,
                timeframe=timeframe,
                timeframe_seconds=timeframe_seconds,
                provider=provider.name,
                data_status=self._derive_status(candles, timeframe_seconds),
                cached=False,
                cache_age_seconds=None,
                fetched_at=self._clock(),
                candles=candles,
                warnings=warnings,
            )
            await self._record_success(
                provider.name,
                latency_ms,
                symbol=symbol,
                timeframe_seconds=timeframe_seconds,
                candles=candles,
                warnings=warnings,
            )
            await self._cache_set(cache_key, series.model_dump(mode="json"))
            return series

        raise MarketDataUnavailable(
            details={
                "symbol": symbol,
                "timeframe": timeframe,
                "attempts": attempts,
            }
        )

    async def get_ticker(self, symbol: str) -> TickerQuote:
        symbol = self._validated_symbol(symbol)
        cache_key = f"v1:ticker:{symbol}"

        hit = await self._cache_get(cache_key)
        if hit is not None:
            try:
                cached = TickerQuote.model_validate(hit.payload)
            except ValueError:
                logger.warning("discarding unreadable ticker cache entry %s", cache_key)
            else:
                return cached.model_copy(
                    update={
                        "cached": True,
                        "cache_age_seconds": round(hit.age_seconds, 1),
                        "data_status": self._ticker_status(cached.fetched_at),
                    }
                )

        attempts: list[dict[str, str]] = []
        for provider in self._providers:
            started = asyncio.get_running_loop().time()
            try:
                snapshot = await provider.fetch_ticker(symbol)
            except ProviderError as exc:
                await self._record_failure(provider.name, exc.message, _elapsed_ms(started))
                attempts.append({"provider": provider.name, "error": exc.message})
                continue
            except Exception:
                logger.exception("unexpected ticker failure: %s", provider.name)
                await self._record_failure(provider.name, "unexpected error", _elapsed_ms(started))
                attempts.append({"provider": provider.name, "error": "unexpected error"})
                continue

            latency_ms = _elapsed_ms(started)
            try:
                quote = self._build_quote(symbol, provider.name, snapshot)
            except ProviderError as exc:
                await self._record_failure(provider.name, exc.message, latency_ms)
                attempts.append({"provider": provider.name, "error": exc.message})
                continue

            await self._record_success(
                provider.name,
                latency_ms,
                symbol=symbol,
                timeframe_seconds=None,
                candles=[],
                warnings=[],
            )
            await self._cache_set(cache_key, quote.model_dump(mode="json"))
            return quote

        raise MarketDataUnavailable(
            details={"symbol": symbol, "attempts": attempts}
        )

    async def stored_provider_states(self) -> list[ProviderState]:
        if self._session_factory is None:
            return [self._unknown_state(name) for name in self.provider_names]

        try:
            async with self._session_factory() as session:
                rows = (
                    await session.execute(
                        select(ProviderHealth)
                        .order_by(desc(ProviderHealth.checked_at))
                        .limit(100)
                    )
                ).scalars()
                latest: dict[str, ProviderHealth] = {}
                for row in rows:
                    latest.setdefault(row.provider, row)
        except Exception:
            logger.exception("could not read provider health")
            return [self._unknown_state(name) for name in self.provider_names]

        states: list[ProviderState] = []
        for provider in self._providers:
            row = latest.get(provider.name)
            if row is None or self._clock() - row.checked_at > timedelta(minutes=15):
                states.append(self._unknown_state(provider.name))
                continue
            states.append(
                ProviderState(
                    provider=provider.name,
                    status=(
                        ProviderStatus.OK
                        if row.status == "ok"
                        else ProviderStatus.ERROR
                    ),
                    latency_ms=row.latency_ms,
                    checked_at=row.checked_at,
                    error=row.error,
                    supported_timeframes=list(provider.supported_timeframes),
                )
            )
        return states

    async def live_provider_states(self) -> list[ProviderState]:
        results = await asyncio.gather(
            *(provider.ping() for provider in self._providers),
            return_exceptions=True,
        )
        states: list[ProviderState] = []
        for provider, result in zip(self._providers, results):
            if isinstance(result, ProviderState):
                states.append(result)
            else:
                states.append(
                    ProviderState(
                        provider=provider.name,
                        status=ProviderStatus.ERROR,
                        checked_at=self._clock(),
                        error="provider probe failed",
                        supported_timeframes=list(provider.supported_timeframes),
                    )
                )
        await self._persist_probe_states(states)
        return states

    async def _persist_probe_states(self, states: Sequence[ProviderState]) -> None:
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as session:
                for state in states:
                    session.add(
                        ProviderHealth(
                            provider=state.provider,
                            status="ok"
                            if state.status == ProviderStatus.OK
                            else "error",
                            latency_ms=state.latency_ms,
                            error=state.error,
                            checked_at=state.checked_at,
                        )
                    )
                await session.commit()
        except Exception:
            logger.warning("could not persist provider probes", exc_info=True)

    def _validated_symbol(self, symbol: str) -> str:
        normalised = normalize_symbol(symbol)
        if not is_valid_symbol(normalised):
            raise UnsupportedSymbol(details={"symbol": symbol})
        return normalised

    def _validate_candles(
        self, candles: Sequence[Candle], timeframe_seconds: int, limit: int
    ) -> tuple[list[Candle], list[str]]:
        now = self._clock()
        warnings: list[str] = []
        seen: dict[datetime, Candle] = {}

        for candle in candles:
            if candle.open_time > now + timedelta(seconds=timeframe_seconds):
                continue
            seen[candle.open_time] = candle

        ordered = [seen[key] for key in sorted(seen)]
        if not ordered:
            raise ProviderError("validation", "no usable candles after validation")

        gaps = 0
        for previous, current in zip(ordered, ordered[1:]):
            delta = (current.open_time - previous.open_time).total_seconds()
            if delta > timeframe_seconds * 1.5:
                gaps += 1

        if len(ordered) < limit:
            warnings.append(f"partial_history: received {len(ordered)} of {limit}")
        if gaps:
            warnings.append(f"data_gaps: {gaps} gap(s) in series")
        duplicates = len(candles) - len(seen)
        if duplicates:
            warnings.append(f"dropped_candles: {duplicates} removed")

        return ordered, warnings

    def _assert_fresh(
        self, candles: Sequence[Candle], timeframe_seconds: int, provider: str
    ) -> None:
        if not candles:
            raise ProviderError(provider, "empty series")
        last_open = candles[-1].open_time
        max_age = timedelta(
            seconds=max(timeframe_seconds * 5, 300)
        )
        if self._clock() - last_open > max_age:
            raise ProviderError(
                provider,
                f"stale data: last candle {last_open.isoformat()} is too old",
            )

    def _derive_status(
        self, candles: Sequence[Candle], timeframe_seconds: int
    ) -> DataStatus:
        if not candles:
            return DataStatus.UNAVAILABLE
        age = (self._clock() - candles[-1].open_time).total_seconds()
        if age <= max(timeframe_seconds * 2, 120):
            return DataStatus.LIVE
        return DataStatus.DELAYED

    def _ticker_status(self, fetched_at: datetime) -> DataStatus:
        age = (self._clock() - fetched_at).total_seconds()
        if age <= 60:
            return DataStatus.LIVE
        if age <= 300:
            return DataStatus.DELAYED
        return DataStatus.DELAYED

    def _build_quote(
        self, symbol: str, provider: str, snapshot: ProviderTicker
    ) -> TickerQuote:
        if snapshot.fetched_at.tzinfo is None:
            snapshot = ProviderTicker(
                bid=snapshot.bid,
                ask=snapshot.ask,
                last=snapshot.last,
                volume_24h=snapshot.volume_24h,
                fetched_at=snapshot.fetched_at.replace(tzinfo=timezone.utc),
                change_24h_pct=snapshot.change_24h_pct,
            )
        age = (self._clock() - snapshot.fetched_at).total_seconds()
        if age > 300:
            raise ProviderError(provider, "stale ticker data")
        if snapshot.ask < snapshot.bid:
            raise ProviderError(provider, "crossed bid/ask in ticker")
        mid = (snapshot.bid + snapshot.ask) / 2
        if mid <= 0:
            raise ProviderError(provider, "invalid mid price")
        spread = round(snapshot.ask - snapshot.bid, 10)
        return TickerQuote(
            symbol=symbol,
            provider=provider,
            data_status=self._ticker_status(snapshot.fetched_at),
            cached=False,
            cache_age_seconds=None,
            fetched_at=snapshot.fetched_at,
            bid=snapshot.bid,
            ask=snapshot.ask,
            last=snapshot.last,
            volume_24h=snapshot.volume_24h,
            spread=spread,
            spread_bps=round(spread / mid * 10_000, 4),
            change_24h_pct=snapshot.change_24h_pct,
            warnings=[],
        )

    def _unknown_state(self, provider: str) -> ProviderState:
        return ProviderState(
            provider=provider,
            status=ProviderStatus.UNKNOWN,
            checked_at=self._clock(),
            supported_timeframes=list(
                next(
                    (
                        p.supported_timeframes
                        for p in self._providers
                        if p.name == provider
                    ),
                    (),
                )
            ),
        )

    async def _cache_get(self, key: str):
        try:
            return await self._cache.get(key)
        except Exception:
            logger.warning("cache read failed for %s", key, exc_info=True)
            return None

    async def _cache_set(self, key: str, payload: dict[str, Any]) -> None:
        try:
            await self._cache.set(
                key, payload, self._settings.market_cache_ttl_seconds
            )
        except Exception:
            logger.warning("cache write failed for %s", key, exc_info=True)

    async def _record_failure(
        self, provider: str, message: str, latency_ms: int
    ) -> None:
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as session:
                session.add(
                    ProviderHealth(
                        provider=provider,
                        status="error",
                        latency_ms=latency_ms,
                        error=message[:500],
                        checked_at=self._clock(),
                    )
                )
                await session.commit()
        except Exception:
            logger.warning("could not persist provider health", exc_info=True)

    async def _record_success(
        self,
        provider: str,
        latency_ms: int,
        *,
        symbol: str,
        timeframe_seconds: int | None,
        candles: Sequence[Candle],
        warnings: Sequence[str],
    ) -> None:
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as session:
                if candles and timeframe_seconds is not None:
                    values = [
                        {
                            "provider": provider,
                            "symbol": symbol,
                            "timeframe_seconds": timeframe_seconds,
                            "open_time": candle.open_time,
                            "open": Decimal(str(candle.open)),
                            "high": Decimal(str(candle.high)),
                            "low": Decimal(str(candle.low)),
                            "close": Decimal(str(candle.close)),
                            "volume": Decimal(str(candle.volume)),
                            "is_final": candle.is_final,
                        }
                        for candle in candles
                    ]
                    stmt = pg_insert(MarketCandle).values(values)
                    stmt = stmt.on_conflict_do_update(
                        constraint="uq_market_candle",
                        set_={
                            "open": stmt.excluded.open,
                            "high": stmt.excluded.high,
                            "low": stmt.excluded.low,
                            "close": stmt.excluded.close,
                            "volume": stmt.excluded.volume,
                            "is_final": stmt.excluded.is_final,
                        },
                    )
                    await session.execute(stmt)

                session.add(
                    ProviderHealth(
                        provider=provider,
                        status="ok",
                        latency_ms=latency_ms,
                        error=None,
                        checked_at=self._clock(),
                    )
                )
                for warning in warnings:
                    session.add(
                        DataQualityEvent(
                            provider=provider,
                            symbol=symbol,
                            timeframe_seconds=timeframe_seconds,
                            severity="warning",
                            code=warning.split(":", 1)[0][:64],
                            detail=warning[:500],
                            created_at=self._clock(),
                        )
                    )
                await session.commit()
        except Exception:
            logger.warning("could not persist market data", exc_info=True)


def _elapsed_ms(started: float) -> int:
    return max(1, int((asyncio.get_running_loop().time() - started) * 1000))
