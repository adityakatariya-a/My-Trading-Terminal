"""Tests for the market engine service: normalisation and provenance."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.errors import MarketDataUnavailable
from app.providers.base import ProviderInstrument, RateLimitSnapshot
from app.providers.coingecko import CoinReference
from app.schemas import DataStatus, ProviderState, ProviderStatus, TickerQuote
from app.services.cache import InMemoryCache
from app.services.market_engine import MarketEngineService
from app.services.streaming import StreamTick
from app.timeutils import utcnow


class FakeProvider:
    name = "binance"
    exchange = "binance"
    supported_timeframes = ("1m", "3m", "5m", "15m", "1h", "1d")

    def __init__(self) -> None:
        self.instrument_calls = 0

    def pair_assets(self, symbol: str) -> tuple[str, str]:
        return symbol.split("-")[0], "USDT"

    def to_exchange_symbol(self, symbol: str) -> str:
        return f"{symbol.split('-')[0]}USDT"

    def rate_limit_snapshot(self) -> RateLimitSnapshot:
        return RateLimitSnapshot(
            provider=self.name, used_weight_1m=10, limit_weight_1m=6000, remaining=5990
        )

    async def ping(self) -> ProviderState:
        return ProviderState(
            provider=self.name,
            status=ProviderStatus.OK,
            latency_ms=5,
            checked_at=utcnow(),
            supported_timeframes=list(self.supported_timeframes),
        )

    async def fetch_instruments(self) -> list[ProviderInstrument]:
        self.instrument_calls += 1
        return [
            ProviderInstrument(
                symbol="BTCUSDT",
                pair="BTC-USDT",
                base_asset="BTC",
                quote_asset="USDT",
                exchange="binance",
                status="TRADING",
            )
        ]


class FakeMarket:
    def __init__(self, quote: TickerQuote | None = None, error: Exception | None = None):
        self._quote = quote
        self._error = error

    async def get_ticker(self, symbol: str) -> TickerQuote:
        if self._error is not None:
            raise self._error
        assert self._quote is not None
        return self._quote

    async def stored_provider_states(self) -> list:
        return []


class FakeStream:
    def __init__(self, ticks: dict[str, StreamTick] | None = None) -> None:
        self._ticks = ticks or {}
        self.enabled = True
        self.symbols = ["BTC-USD"]

    def latest(self, symbol: str) -> StreamTick | None:
        return self._ticks.get(symbol)

    def latest_all(self) -> list[StreamTick]:
        return list(self._ticks.values())

    def health(self):
        from app.schemas import ConnectionHealthRead

        return ConnectionHealthRead(
            provider="binance",
            kind="websocket",
            status="connected",
            connected=True,
            reconnects=0,
            messages=5,
            errors=0,
        )


class FakeCoinGecko:
    name = "coingecko"

    async def fetch_markets(self, *, limit: int = 50) -> list[CoinReference]:
        return [
            CoinReference(
                coingecko_id="bitcoin",
                symbol="BTC",
                name="Bitcoin",
                price_usd=60000.0,
                market_cap_usd=1_200_000_000_000,
                market_cap_rank=1,
                change_24h_pct=1.0,
                volume_24h_usd=30_000_000_000,
                image_url=None,
                fetched_at=utcnow(),
            )
        ]

    async def ping(self) -> ProviderState:
        return ProviderState(
            provider=self.name,
            status=ProviderStatus.OK,
            latency_ms=8,
            checked_at=utcnow(),
        )


def settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        stream_symbols=("BTC-USD",),
    )


def rest_quote(symbol: str = "BTC-USD") -> TickerQuote:
    now = utcnow()
    return TickerQuote(
        symbol=symbol,
        provider="binance",
        data_status=DataStatus.LIVE,
        fetched_at=now,
        bid=100.0,
        ask=100.1,
        last=100.05,
        volume_24h=1234.0,
        spread=0.1,
        spread_bps=9.99,
        change_24h_pct=2.0,
    )


def engine(market: FakeMarket, stream=None, coingecko=None) -> MarketEngineService:
    return MarketEngineService(
        settings=settings(),
        providers=[FakeProvider()],
        market_service=market,
        cache=InMemoryCache(),
        coingecko=coingecko,
        stream=stream,
    )


async def test_overview_uses_stream_tick():
    now = utcnow()
    tick = StreamTick(
        symbol="BTC-USD",
        exchange="binance",
        exchange_symbol="BTCUSDT",
        bid=100.0,
        ask=100.1,
        last=100.05,
        spread_bps=9.99,
        event_time=now,
        received_at=now,
    )
    service = engine(FakeMarket(quote=rest_quote()), stream=FakeStream({"BTC-USD": tick}))
    overview = await service.overview(["BTC-USD"])

    assert len(overview.quotes) == 1
    quote = overview.quotes[0]
    assert quote.source == "websocket"
    assert quote.is_realtime is True
    assert quote.data_status == DataStatus.LIVE
    assert quote.quote_asset == "USDT"
    assert any("USDT" in note for note in quote.notes)
    assert overview.stream_enabled


async def test_overview_falls_back_to_rest():
    service = engine(FakeMarket(quote=rest_quote()))
    overview = await service.overview(["BTC-USD"])

    quote = overview.quotes[0]
    assert quote.source == "rest"
    assert quote.is_realtime is False
    assert quote.data_status == DataStatus.DELAYED
    assert any("REST poll" in note for note in quote.notes)
    assert quote.volume_24h == 1234.0
    assert quote.change_24h_pct == 2.0


async def test_overview_reports_unavailable_not_fabricated():
    service = engine(FakeMarket(error=MarketDataUnavailable(details={"reason": "down"})))
    overview = await service.overview(["BTC-USD", "ETH-USD"])

    assert overview.quotes == []
    assert len(overview.unavailable) == 2
    assert all(item.symbol in {"BTC-USD", "ETH-USD"} for item in overview.unavailable)


async def test_pairs_are_cached():
    provider = FakeProvider()
    service = MarketEngineService(
        settings=settings(),
        providers=[provider],
        market_service=FakeMarket(quote=rest_quote()),
        cache=InMemoryCache(),
    )
    first = await service.pairs()
    second = await service.pairs()

    assert provider.instrument_calls == 1
    assert first.pairs[0].symbol == "BTC-USDT"
    assert first.pairs[0].quote_asset == "USDT"
    assert second.pairs == first.pairs


async def test_reference_is_always_delayed():
    service = engine(FakeMarket(quote=rest_quote()), coingecko=FakeCoinGecko())
    result = await service.reference(limit=1)

    assert result.source == "coingecko"
    assert result.data_status == DataStatus.DELAYED
    assert result.coins[0].data_status == DataStatus.DELAYED


async def test_reference_without_aggregator_raises():
    service = engine(FakeMarket(quote=rest_quote()))
    with pytest.raises(MarketDataUnavailable):
        await service.reference()


async def test_status_shape():
    service = engine(
        FakeMarket(quote=rest_quote()), stream=FakeStream(), coingecko=FakeCoinGecko()
    )
    status = await service.status(probe=True)

    assert status.streaming_enabled
    assert len(status.connections) == 1
    assert status.connections[0].connected
    names = {p.provider for p in status.providers}
    assert "binance" in names and "coingecko" in names
    binance = next(p for p in status.providers if p.provider == "binance")
    assert binance.used_weight_1m == 10
    coingecko = next(p for p in status.providers if p.provider == "coingecko")
    assert coingecko.kind == "aggregator"
