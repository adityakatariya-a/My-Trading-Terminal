"""Tests for the Binance REST adapter.

All network calls are mocked with respx; fixtures are synthetic. These verify
host failover on geo-block, rate-limit handling, symbol resolution and that
malformed klines are dropped rather than repaired.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest
import respx

from app.errors import ProviderError, ProviderUnsupported
from app.providers.binance import BINANCE_HOSTS, BinanceProvider
from app.timeutils import utcnow

VISION, US, COM = BINANCE_HOSTS

EXCHANGE_INFO = {
    "symbols": [
        {
            "symbol": "BTCUSDT",
            "baseAsset": "BTC",
            "quoteAsset": "USDT",
            "status": "TRADING",
            "filters": [],
        },
        {
            "symbol": "ETHUSDT",
            "baseAsset": "ETH",
            "quoteAsset": "USDT",
            "status": "TRADING",
            "filters": [],
        },
        {
            "symbol": "ETHBTC",
            "baseAsset": "ETH",
            "quoteAsset": "BTC",
            "status": "TRADING",
            "filters": [],
        },
    ]
}


def kline(open_time: datetime, *, o=100.0, h=101.0, l=99.0, c=100.5, v=10.0, close_offset=60):
    ms = int(open_time.timestamp() * 1000)
    return [
        ms,
        str(o),
        str(h),
        str(l),
        str(c),
        str(v),
        ms + close_offset * 1000,
        "0",
        0,
        "0",
        "0",
        "0",
    ]


def aligned(seconds: int, count: int) -> list[datetime]:
    now = int(utcnow().timestamp()) // seconds * seconds
    return [
        datetime.fromtimestamp(now - (count - 1 - i) * seconds, tz=timezone.utc)
        for i in range(count)
    ]


def mock_exchange_info(host: str = VISION) -> None:
    respx.get(f"{host}/api/v3/exchangeInfo").mock(
        return_value=httpx.Response(200, json=EXCHANGE_INFO)
    )


@pytest.fixture
def provider():
    return BinanceProvider()


@respx.mock
async def test_native_3m_candles(provider):
    times = aligned(180, 4)
    mock_exchange_info()
    route = respx.get(f"{VISION}/api/v3/klines").mock(
        return_value=httpx.Response(200, json=[kline(t, close_offset=180) for t in times])
    )
    try:
        candles = await provider.fetch_candles("BTC-USD", "3m", 4)
    finally:
        await provider.aclose()

    assert len(candles) == 4
    assert route.calls[0].request.url.params["interval"] == "3m"
    assert route.calls[0].request.url.params["symbol"] == "BTCUSDT"
    assert [c.open_time for c in candles] == sorted(c.open_time for c in candles)


@respx.mock
async def test_host_failover_on_geo_block(provider):
    respx.get(f"{VISION}/api/v3/exchangeInfo").mock(
        return_value=httpx.Response(451, json={"msg": "restricted"})
    )
    mock_exchange_info(US)
    times = aligned(60, 2)
    respx.get(f"{US}/api/v3/klines").mock(
        return_value=httpx.Response(200, json=[kline(t) for t in times])
    )
    try:
        candles = await provider.fetch_candles("BTC-USD", "1m", 2)
    finally:
        await provider.aclose()

    assert len(candles) == 2
    assert provider.rate_limit_snapshot().notes == ["served by https://api.binance.us"]


@respx.mock
async def test_all_hosts_blocked_raises(provider):
    for host in (VISION, US, COM):
        respx.get(f"{host}/api/v3/exchangeInfo").mock(
            return_value=httpx.Response(451, json={"msg": "restricted"})
        )
    with pytest.raises(ProviderError):
        await provider.fetch_instruments()
    await provider.aclose()


@respx.mock
async def test_rate_limit_raises(provider):
    mock_exchange_info()
    respx.get(f"{VISION}/api/v3/klines").mock(
        return_value=httpx.Response(429, headers={"retry-after": "30"}, json={})
    )
    with pytest.raises(ProviderError) as info:
        await provider.fetch_candles("BTC-USD", "1m", 2)
    assert "rate limited" in info.value.message
    assert provider.rate_limit_snapshot().retry_after_seconds == 30
    await provider.aclose()


@respx.mock
async def test_invalid_symbol_rejected(provider):
    mock_exchange_info()
    with pytest.raises(ProviderError) as info:
        await provider.resolve_symbol("FOO-USD")
    assert "invalid market symbol" in info.value.message
    await provider.aclose()


@respx.mock
async def test_malformed_klines_are_dropped(provider):
    times = aligned(60, 4)
    good = [kline(t) for t in times]
    bad = kline(times[1], h=90.0, l=110.0)  # high below low
    duplicate = kline(times[0], c=100.6)  # same timestamp, valid OHLC
    future = kline(utcnow() + timedelta(minutes=5))
    mock_exchange_info()
    respx.get(f"{VISION}/api/v3/klines").mock(
        return_value=httpx.Response(200, json=good + [bad, duplicate, future])
    )
    try:
        candles = await provider.fetch_candles("BTC-USD", "1m", 10)
    finally:
        await provider.aclose()

    assert len(candles) == 4  # bad + future dropped, duplicate collapsed
    assert max(c.open_time for c in candles) < utcnow()


async def test_unsupported_timeframe(provider):
    with pytest.raises(ProviderUnsupported):
        await provider.fetch_candles("BTC-USD", "4h", 10)
    await provider.aclose()


@respx.mock
async def test_ticker_and_book_ticker(provider):
    mock_exchange_info()
    respx.get(f"{VISION}/api/v3/ticker/24hr").mock(
        return_value=httpx.Response(
            200,
            json={
                "lastPrice": "100.5",
                "bidPrice": "100.4",
                "askPrice": "100.6",
                "volume": "1234",
                "priceChangePercent": "2.5",
            },
        )
    )
    respx.get(f"{VISION}/api/v3/ticker/bookTicker").mock(
        return_value=httpx.Response(
            200, json={"bidPrice": "100.4", "askPrice": "100.6"}
        )
    )
    try:
        ticker = await provider.fetch_ticker("BTC-USD")
        book = await provider.fetch_book_ticker("BTC-USD")
    finally:
        await provider.aclose()

    assert ticker.last == 100.5
    assert ticker.change_24h_pct == 2.5
    assert book.bid == 100.4 and book.ask == 100.6


@respx.mock
async def test_ticker_crossed_market_rejected(provider):
    mock_exchange_info()
    respx.get(f"{VISION}/api/v3/ticker/24hr").mock(
        return_value=httpx.Response(
            200,
            json={"lastPrice": "100", "bidPrice": "101", "askPrice": "100", "volume": "1"},
        )
    )
    with pytest.raises(ProviderError):
        await provider.fetch_ticker("BTC-USD")
    await provider.aclose()


@respx.mock
async def test_pair_assets_reports_real_quote(provider):
    mock_exchange_info()
    await provider.fetch_instruments()
    assert provider.pair_assets("BTC-USD") == ("BTC", "USDT")
    await provider.aclose()


@respx.mock
async def test_ping_reports_state(provider):
    respx.get(f"{VISION}/api/v3/time").mock(
        return_value=httpx.Response(200, json={"serverTime": 1})
    )
    try:
        state = await provider.ping()
    finally:
        await provider.aclose()
    assert state.status.value == "ok"
