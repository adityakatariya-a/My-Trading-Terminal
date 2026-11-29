"""Tests for the Coinbase and Kraken adapters.

Fixtures in tests/fixtures were recorded from the live public endpoints and are
trimmed for size. They are historical provider responses, not live data.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx

from app.errors import ProviderError, ProviderUnsupported
from app.providers import CoinbaseProvider, KrakenProvider

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str):
    return json.loads((FIXTURES / name).read_text())


@pytest.mark.asyncio
async def test_coinbase_candles_are_ordered_and_complete():
    provider = CoinbaseProvider(base_url="https://coinbase.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://coinbase.test/products/BTC-USD/candles").mock(
                return_value=httpx.Response(200, json=load("coinbase_candles.json"))
            )
            candles = await provider.fetch_candles("BTC-USD", "1m", 6)
    finally:
        await provider.aclose()

    assert len(candles) == 6
    times = [candle.open_time for candle in candles]
    assert times == sorted(times)
    for candle in candles:
        assert candle.high >= max(candle.open, candle.close, candle.low)
        assert candle.low <= min(candle.open, candle.close, candle.high)
        assert candle.volume >= 0


@pytest.mark.asyncio
async def test_coinbase_ticker_parses_bid_ask():
    provider = CoinbaseProvider(base_url="https://coinbase.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://coinbase.test/products/BTC-USD/ticker").mock(
                return_value=httpx.Response(200, json=load("coinbase_ticker.json"))
            )
            ticker = await provider.fetch_ticker("BTC-USD")
    finally:
        await provider.aclose()

    assert ticker.bid > 0
    assert ticker.ask >= ticker.bid
    assert ticker.last > 0


@pytest.mark.asyncio
async def test_coinbase_http_error_is_wrapped():
    provider = CoinbaseProvider(base_url="https://coinbase.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://coinbase.test/products/BTC-USD/ticker").mock(
                return_value=httpx.Response(500, json={"message": "boom"})
            )
            with pytest.raises(ProviderError):
                await provider.fetch_ticker("BTC-USD")
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_coinbase_rejects_incomplete_ticker():
    provider = CoinbaseProvider(base_url="https://coinbase.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://coinbase.test/products/BTC-USD/ticker").mock(
                return_value=httpx.Response(200, json={"price": "100"})
            )
            with pytest.raises(ProviderError):
                await provider.fetch_ticker("BTC-USD")
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_kraken_candles_use_xbt_pair_alias():
    provider = KrakenProvider(base_url="https://kraken.test", timeout=5)
    try:
        with respx.mock:
            route = respx.get("https://kraken.test/0/public/OHLC").mock(
                return_value=httpx.Response(200, json=load("kraken_ohlc.json"))
            )
            candles = await provider.fetch_candles("BTC-USD", "1m", 8)
    finally:
        await provider.aclose()

    assert route.called
    assert route.calls[0].request.url.params["pair"] == "XBTUSD"
    assert len(candles) == 8
    times = [candle.open_time for candle in candles]
    assert times == sorted(times)


@pytest.mark.asyncio
async def test_kraken_ticker_parses_last_and_spread_inputs():
    provider = KrakenProvider(base_url="https://kraken.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://kraken.test/0/public/Ticker").mock(
                return_value=httpx.Response(200, json=load("kraken_ticker.json"))
            )
            ticker = await provider.fetch_ticker("BTC-USD")
    finally:
        await provider.aclose()

    assert ticker.bid > 0
    assert ticker.ask >= ticker.bid
    assert ticker.last > 0


@pytest.mark.asyncio
async def test_kraken_api_error_is_wrapped():
    provider = KrakenProvider(base_url="https://kraken.test", timeout=5)
    try:
        with respx.mock:
            respx.get("https://kraken.test/0/public/OHLC").mock(
                return_value=httpx.Response(
                    200, json={"error": ["EQuery:Unknown asset pair"], "result": {}}
                )
            )
            with pytest.raises(ProviderError):
                await provider.fetch_candles("BTC-USD", "1m", 8)
    finally:
        await provider.aclose()


@pytest.mark.asyncio
async def test_kraken_rejects_unsupported_timeframe():
    provider = KrakenProvider(base_url="https://kraken.test", timeout=5)
    try:
        with pytest.raises(ProviderUnsupported):
            await provider.fetch_candles("BTC-USD", "4h", 8)
    finally:
        await provider.aclose()
