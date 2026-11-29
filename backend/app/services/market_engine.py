"""Market data engine: normalisation, aggregation and status.

This service sits above the provider adapters. It normalises every quote into a
single shape that always carries exchange, pair, timestamp, source, freshness
and real-time/delayed provenance, and it never promotes delayed data to live.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import DEFAULT_WATCHLIST, Settings
from app.errors import MarketDataUnavailable
from app.models import MarketReference
from app.providers.base import MarketDataProvider, normalize_symbol
from app.providers.coingecko import CoinGeckoProvider
from app.schemas import (
    DataStatus,
    MarketOverviewRead,
    MarketPairRead,
    MarketPairsRead,
    MarketQuoteRead,
    MarketStatusRead,
    ProviderStatusRead,
    ReferenceCoinRead,
    ReferenceListRead,
    UnavailableQuote,
)
from app.services.cache import Cache
from app.services.market_data import MarketDataService
from app.services.streaming import STALE_TICK_SECONDS, StreamManager
from app.services.validation import ValidationError, validate_quote
from app.timeutils import utcnow

logger = logging.getLogger(__name__)


class MarketEngineService:
    def __init__(
        self,
        *,
        settings: Settings,
        providers: Sequence[MarketDataProvider],
        market_service: MarketDataService,
        cache: Cache,
        session_factory: async_sessionmaker[AsyncSession] | None = None,
        coingecko: CoinGeckoProvider | None = None,
        stream: StreamManager | None = None,
    ) -> None:
        self._settings = settings
        self._providers = list(providers)
        self._market = market_service
        self._cache = cache
        self._session_factory = session_factory
        self._coingecko = coingecko
        self._stream = stream

    # -- overview ----------------------------------------------------------

    async def overview(self, symbols: Sequence[str] | None = None) -> MarketOverviewRead:
        wanted = [
            normalize_symbol(symbol)
            for symbol in (symbols or self._default_symbols())
        ]
        results = await asyncio.gather(
            *(self._quote(symbol) for symbol in wanted), return_exceptions=True
        )
        quotes: list[MarketQuoteRead] = []
        unavailable: list[UnavailableQuote] = []
        for symbol, result in zip(wanted, results):
            if isinstance(result, MarketQuoteRead):
                quotes.append(result)
            elif isinstance(result, MarketDataUnavailable):
                unavailable.append(
                    UnavailableQuote(symbol=symbol, reason=_reason(result))
                )
            elif isinstance(result, ValidationError):
                unavailable.append(
                    UnavailableQuote(symbol=symbol, reason=f"{result.code}: {result.detail}")
                )
            elif isinstance(result, Exception):
                logger.warning("overview quote failed for %s", symbol, exc_info=result)
                unavailable.append(
                    UnavailableQuote(symbol=symbol, reason="provider error")
                )
        return MarketOverviewRead(
            generated_at=utcnow(),
            quotes=quotes,
            unavailable=unavailable,
            stream_enabled=bool(self._stream and self._stream.enabled),
        )

    async def _quote(self, symbol: str) -> MarketQuoteRead:
        tick = self._stream.latest(symbol) if self._stream is not None else None
        if tick is not None:
            age = (utcnow() - tick.received_at).total_seconds()
            if age <= STALE_TICK_SECONDS * 3:
                validation = validate_quote(
                    bid=tick.bid,
                    ask=tick.ask,
                    last=tick.last,
                    fetched_at=tick.received_at,
                    max_age_seconds=STALE_TICK_SECONDS,
                )
                base, quote = self._assets(symbol, tick.exchange)
                return MarketQuoteRead(
                    symbol=symbol,
                    exchange=tick.exchange,
                    exchange_symbol=tick.exchange_symbol,
                    base_asset=base,
                    quote_asset=quote,
                    last=validation.last,
                    bid=validation.bid,
                    ask=validation.ask,
                    spread=validation.spread,
                    spread_bps=validation.spread_bps,
                    volume_24h=None,
                    change_24h_pct=None,
                    data_status=(
                        DataStatus.LIVE if not validation.is_stale else DataStatus.DELAYED
                    ),
                    is_realtime=True,
                    source="websocket",
                    fetched_at=tick.received_at,
                    age_seconds=round(validation.age_seconds, 3),
                    notes=_proxy_notes(quote),
                )

        quote = await self._market.get_ticker(symbol)
        validation = validate_quote(
            bid=quote.bid,
            ask=quote.ask,
            last=quote.last,
            fetched_at=quote.fetched_at,
            max_age_seconds=60.0,
        )
        base, quote_asset = self._assets(symbol, quote.provider)
        provider = self._provider(quote.provider)
        exchange_symbol = (
            provider.to_exchange_symbol(symbol)
            if provider is not None
            else symbol.replace("-", "")
        )
        # A REST poll is never presented as live: only a streamed tick is.
        status = DataStatus.DELAYED
        notes = _proxy_notes(quote_asset)
        notes.append("REST poll — not a live stream tick.")
        if validation.is_stale:
            notes.append("REST quote is older than 60s.")
        return MarketQuoteRead(
            symbol=symbol,
            exchange=quote.provider,
            exchange_symbol=exchange_symbol,
            base_asset=base,
            quote_asset=quote_asset,
            last=validation.last,
            bid=validation.bid,
            ask=validation.ask,
            spread=validation.spread,
            spread_bps=validation.spread_bps,
            volume_24h=quote.volume_24h,
            change_24h_pct=quote.change_24h_pct,
            data_status=status,
            is_realtime=False,
            source="rest",
            fetched_at=quote.fetched_at,
            age_seconds=round(validation.age_seconds, 3),
            notes=notes,
        )

    def _default_symbols(self) -> list[str]:
        if self._stream is not None and self._stream.symbols:
            return self._stream.symbols
        return list(DEFAULT_WATCHLIST)

    def _provider(self, name: str) -> MarketDataProvider | None:
        return next((p for p in self._providers if p.name == name), None)

    def _assets(self, symbol: str, provider_name: str) -> tuple[str, str]:
        provider = self._provider(provider_name)
        if provider is not None:
            return provider.pair_assets(symbol)
        base, _, quote = symbol.partition("-")
        return base, quote or "USD"

    # -- pairs -------------------------------------------------------------

    async def pairs(self, *, limit: int = 500) -> MarketPairsRead:
        cached = await self._cache_get("pairs:binance")
        if cached is not None:
            try:
                return MarketPairsRead.model_validate(cached)
            except ValueError:
                pass

        provider = next(
            (p for p in self._providers if p.exchange == "binance"), None
        )
        if provider is None:
            raise MarketDataUnavailable(details={"reason": "no exchange adapter"})
        instruments = await provider.fetch_instruments()
        instruments.sort(key=lambda item: item.symbol)
        payload = MarketPairsRead(
            exchange=provider.exchange,
            fetched_at=utcnow(),
            pairs=[
                MarketPairRead(
                    symbol=item.pair,
                    exchange_symbol=item.symbol,
                    base_asset=item.base_asset,
                    quote_asset=item.quote_asset,
                    exchange=item.exchange,
                    status=item.status,
                )
                for item in instruments[: max(1, limit)]
            ],
        )
        await self._cache_set(
            "pairs:binance", payload.model_dump(mode="json"), self._settings.pairs_cache_ttl_seconds
        )
        return payload

    # -- reference (aggregator) -------------------------------------------

    async def reference(self, *, limit: int = 50) -> ReferenceListRead:
        if self._coingecko is None:
            raise MarketDataUnavailable(details={"reason": "aggregator not configured"})
        key = f"reference:coingecko:{limit}"
        cached = await self._cache_get(key)
        if cached is not None:
            try:
                return ReferenceListRead.model_validate(cached)
            except ValueError:
                pass

        rows = await self._coingecko.fetch_markets(limit=limit)
        payload = ReferenceListRead(
            source="coingecko",
            fetched_at=utcnow(),
            coins=[
                ReferenceCoinRead(
                    coingecko_id=row.coingecko_id,
                    symbol=row.symbol,
                    name=row.name,
                    price_usd=row.price_usd,
                    market_cap_usd=row.market_cap_usd,
                    market_cap_rank=row.market_cap_rank,
                    change_24h_pct=row.change_24h_pct,
                    volume_24h_usd=row.volume_24h_usd,
                    image_url=row.image_url,
                    fetched_at=row.fetched_at,
                    data_status=DataStatus.DELAYED,
                    notes=row.notes,
                )
                for row in rows
            ],
        )
        await self._cache_set(
            key,
            payload.model_dump(mode="json"),
            self._settings.coingecko_cache_ttl_seconds,
        )
        await self._persist_reference(rows)
        return payload

    async def _persist_reference(self, rows) -> None:
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as session:
                for row in rows:
                    existing = await session.scalar(
                        select(MarketReference).where(
                            MarketReference.coingecko_id == row.coingecko_id
                        )
                    )
                    values = dict(
                        symbol=row.symbol,
                        name=row.name,
                        price_usd=_decimal(row.price_usd),
                        market_cap_usd=_decimal(row.market_cap_usd),
                        market_cap_rank=row.market_cap_rank,
                        change_24h_pct=_decimal(row.change_24h_pct),
                        volume_24h_usd=_decimal(row.volume_24h_usd),
                        image_url=row.image_url,
                        data_status="delayed",
                        fetched_at=row.fetched_at,
                    )
                    if existing is None:
                        session.add(
                            MarketReference(coingecko_id=row.coingecko_id, **values)
                        )
                    else:
                        for key, value in values.items():
                            setattr(existing, key, value)
                await session.commit()
        except Exception:  # noqa: BLE001 - persistence is best effort
            logger.warning("could not persist market reference", exc_info=True)

    # -- status ------------------------------------------------------------

    async def status(self, *, probe: bool = False) -> MarketStatusRead:
        stored = {state.provider: state for state in await self._market.stored_provider_states()}
        providers: list[ProviderStatusRead] = []
        for provider in self._providers:
            snapshot = provider.rate_limit_snapshot()
            state = await provider.ping() if probe else stored.get(provider.name)
            providers.append(
                ProviderStatusRead(
                    provider=provider.name,
                    kind="exchange",
                    status=state.status.value if state is not None else "unknown",
                    latency_ms=state.latency_ms if state is not None else None,
                    checked_at=state.checked_at if state is not None else None,
                    error=state.error if state is not None else None,
                    supported_timeframes=list(provider.supported_timeframes),
                    used_weight_1m=snapshot.used_weight_1m,
                    limit_weight_1m=snapshot.limit_weight_1m,
                    notes=list(snapshot.notes),
                )
            )

        if self._coingecko is not None:
            state = await self._coingecko.ping() if probe else None
            providers.append(
                ProviderStatusRead(
                    provider=self._coingecko.name,
                    kind="aggregator",
                    status=state.status.value if state is not None else "unknown",
                    latency_ms=state.latency_ms if state is not None else None,
                    checked_at=state.checked_at if state is not None else None,
                    error=state.error if state is not None else None,
                    supported_timeframes=[],
                    notes=["Reference/discovery only; prices are delayed."],
                )
            )

        connections = [self._stream.health()] if self._stream is not None else []
        return MarketStatusRead(
            generated_at=utcnow(),
            streaming_enabled=bool(self._stream and self._stream.enabled),
            connections=connections,
            providers=providers,
        )

    # -- cache helpers -----------------------------------------------------

    async def _cache_get(self, key: str) -> dict | None:
        try:
            hit = await self._cache.get(key)
            return hit.payload if hit is not None else None
        except Exception:  # noqa: BLE001
            return None

    async def _cache_set(self, key: str, payload: dict, ttl: int) -> None:
        try:
            await self._cache.set(key, payload, ttl)
        except Exception:  # noqa: BLE001
            logger.debug("market engine cache write failed", exc_info=True)


def _proxy_notes(quote_asset: str) -> list[str]:
    if quote_asset != "USD":
        return [f"Quoted in {quote_asset}, used as a USD proxy — not a USD pair."]
    return []


def _reason(exc: MarketDataUnavailable) -> str:
    details = exc.details or {}
    attempts = details.get("attempts")
    if isinstance(attempts, list) and attempts:
        first = attempts[0]
        if isinstance(first, dict) and first.get("error"):
            return f"providers failed: {first['error']}"[:200]
    return exc.message


def _decimal(value: float | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))
