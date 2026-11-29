"""Tests for the CoinGecko reference adapter.

CoinGecko is an aggregator: every row is tagged ``delayed`` and it must never be
presented as a tradable tick.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from app.errors import ProviderError
from app.providers.coingecko import CoinGeckoProvider

BASE = "https://api.coingecko.test"

MARKETS = [
    {
        "id": "bitcoin",
        "symbol": "btc",
        "name": "Bitcoin",
        "current_price": 60000.0,
        "market_cap": 1_200_000_000_000,
        "market_cap_rank": 1,
        "price_change_percentage_24h": 1.5,
        "total_volume": 30_000_000_000,
        "image": "https://example.test/btc.png",
    },
    {
        "id": "ethereum",
        "symbol": "eth",
        "name": "Ethereum",
        "current_price": 3000.0,
        "market_cap": 360_000_000_000,
        "market_cap_rank": 2,
        "price_change_percentage_24h": -0.5,
        "total_volume": 15_000_000_000,
        "image": "https://example.test/eth.png",
    },
]


def provider() -> CoinGeckoProvider:
    return CoinGeckoProvider(base_url=BASE)


async def test_markets_parsed_and_tagged_delayed():
    p = provider()
    try:
        with respx.mock:
            respx.get(f"{BASE}/api/v3/coins/markets").mock(
                return_value=httpx.Response(200, json=MARKETS)
            )
            rows = await p.fetch_markets(limit=2)
    finally:
        await p.aclose()

    assert [r.symbol for r in rows] == ["BTC", "ETH"]
    assert all(r.data_status == "delayed" for r in rows)
    assert rows[0].market_cap_rank == 1
    assert any("delayed" in note for note in rows[0].notes)


async def test_rate_limit_raises():
    p = provider()
    try:
        with respx.mock:
            respx.get(f"{BASE}/api/v3/coins/markets").mock(
                return_value=httpx.Response(429, headers={"retry-after": "60"})
            )
            with pytest.raises(ProviderError) as info:
                await p.fetch_markets()
    finally:
        await p.aclose()
    assert "rate limited" in info.value.message


async def test_empty_payload_raises():
    p = provider()
    try:
        with respx.mock:
            respx.get(f"{BASE}/api/v3/coins/markets").mock(
                return_value=httpx.Response(200, json=[])
            )
            with pytest.raises(ProviderError):
                await p.fetch_markets()
    finally:
        await p.aclose()


async def test_ping_ok():
    p = provider()
    try:
        with respx.mock:
            respx.get(f"{BASE}/api/v3/ping").mock(
                return_value=httpx.Response(200, json={"gecko_says": "ok"})
            )
            state = await p.ping()
    finally:
        await p.aclose()
    assert state.status.value == "ok"
