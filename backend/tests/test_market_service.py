from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.errors import MarketDataUnavailable, ProviderError, UnsupportedSymbol, UnsupportedTimeframe
from app.providers.base import MarketDataProvider, ProviderTicker
from app.schemas import Candle
from app.services.cache import InMemoryCache
from app.services.market_data import MarketDataService
from app.timeutils import utcnow

TF = 60


def make_candles(now: datetime, count: int = 100, tf: int = TF) -> list[Candle]:
    aligned = int(now.timestamp()) // tf * tf
    candles = []
    for index in range(count):
        open_time = datetime.fromtimestamp(
            aligned - (count - 1 - index) * tf, tz=timezone.utc
        )
        base = 100.0 + index * 0.5
        candles.append(
            Candle(
                open_time=open_time,
                open=base,
                high=base + 1.0,
                low=base - 1.0,
                close=base + 0.2,
                volume=10.0 + index,
                is_final=open_time + timedelta(seconds=tf) <= now,
            )
        )
    return candles


class FakeProvider(MarketDataProvider):
    name = "fake"

    def __init__(
        self,
        name: str = "fake",
        *,
        candles: list[Candle] | None = None,
        ticker: ProviderTicker | None = None,
        error: Exception | None = None,
        supported: tuple[str, ...] = ("1m", "5m", "1h"),
    ) -> None:
        self.name = name
        self.supported_timeframes = supported
        self._candles = candles
        self._ticker = ticker
        self._error = error
        self.calls = 0

    async def fetch_candles(self, symbol, timeframe, limit):
        self.calls += 1
        if self._error:
            raise self._error
        data = self._candles or make_candles(utcnow(), limit)
        return data[-limit:]

    async def fetch_ticker(self, symbol):
        self.calls += 1
        if self._error:
            raise self._error
        if self._ticker is None:
            raise ProviderError(self.name, "no ticker")
        return self._ticker

    async def ping(self):
        raise NotImplementedError


def build_settings() -> Settings:
    return Settings(
        database_url="postgresql://localhost/test",
        engine_api_token="test-token",
        market_cache_ttl_seconds=20,
        market_max_candles=500,
    )


def build_service(*providers: MarketDataProvider) -> MarketDataService:
    return MarketDataService(
        providers=list(providers),
        cache=InMemoryCache(),
        settings=build_settings(),
    )


@pytest.mark.asyncio
async def test_normalizes_symbol_and_caches_series():
    provider = FakeProvider("coinbase")
    service = build_service(provider)

    first = await service.get_candles("btc-usd", "1m", 50)
    assert first.symbol == "BTC-USD"
    assert first.provider == "coinbase"
    assert len(first.candles) == 50
    assert first.cached is False
    assert first.data_status.value == "live"

    second = await service.get_candles("BTC-USD", "1m", 50)
    assert second.cached is True
    assert provider.calls == 1


@pytest.mark.asyncio
async def test_fails_over_to_second_provider():
    primary = FakeProvider("coinbase", error=ProviderError("coinbase", "down"))
    secondary = FakeProvider("kraken")
    service = build_service(primary, secondary)

    series = await service.get_candles("BTC-USD", "1m", 30)
    assert series.provider == "kraken"
    assert primary.calls == 1
    assert secondary.calls == 1


@pytest.mark.asyncio
async def test_raises_when_all_providers_fail():
    primary = FakeProvider("coinbase", error=ProviderError("coinbase", "down"))
    secondary = FakeProvider("kraken", error=ProviderError("kraken", "down"))
    service = build_service(primary, secondary)

    with pytest.raises(MarketDataUnavailable) as excinfo:
        await service.get_candles("BTC-USD", "1m", 30)
    assert len(excinfo.value.details["attempts"]) == 2


@pytest.mark.asyncio
async def test_stale_series_triggers_failover():
    now = utcnow()
    stale = make_candles(now - timedelta(hours=2), 60)
    primary = FakeProvider("coinbase", candles=stale)
    secondary = FakeProvider("kraken")
    service = build_service(primary, secondary)

    series = await service.get_candles("BTC-USD", "1m", 30)
    assert series.provider == "kraken"
    assert series.data_status.value == "live"


@pytest.mark.asyncio
async def test_rejects_invalid_symbol_and_timeframe():
    service = build_service(FakeProvider())
    with pytest.raises(UnsupportedSymbol):
        await service.get_candles("BTCUSDT", "1m", 30)
    with pytest.raises(UnsupportedTimeframe):
        await service.get_candles("BTC-USD", "4h", 30)


@pytest.mark.asyncio
async def test_ticker_spread_is_computed():
    now = utcnow()
    ticker = ProviderTicker(bid=100.0, ask=100.1, last=100.05, volume_24h=5.0, fetched_at=now)
    service = build_service(FakeProvider("coinbase", ticker=ticker))

    quote = await service.get_ticker("BTC-USD")
    assert quote.spread == pytest.approx(0.1)
    assert quote.spread_bps == pytest.approx(0.1 / 100.05 * 10_000, rel=1e-6)
    assert quote.data_status.value == "live"


@pytest.mark.asyncio
async def test_crossed_ticker_is_rejected():
    now = utcnow()
    ticker = ProviderTicker(bid=101.0, ask=100.0, last=100.5, volume_24h=5.0, fetched_at=now)
    service = build_service(FakeProvider("coinbase", ticker=ticker))

    with pytest.raises(MarketDataUnavailable):
        await service.get_ticker("BTC-USD")
