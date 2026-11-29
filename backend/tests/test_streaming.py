"""Tests for the live stream manager.

Covers tick fan-out, connection health, automatic reconnection after a silent
feed and host failover on a geo-blocked stream endpoint.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.config import Settings
from app.services.streaming import STALE_TICK_SECONDS, StreamManager, StreamTick


class FakeProvider:
    name = "binance"
    exchange = "binance"
    stream_urls = ("wss://stream.one", "wss://stream.two")
    supported_timeframes = ("1m",)

    def to_exchange_symbol(self, symbol: str) -> str:
        return f"{symbol.split('-')[0]}USDT"

    def to_canonical_symbol(self, exchange_symbol: str) -> str:
        native = exchange_symbol.upper()
        if native.endswith("USDT"):
            return f"{native[:-4]}-USD"
        return native


class FakeConnection:
    def __init__(self, messages: list[str]) -> None:
        self._messages = list(messages)
        self.closed = False

    async def recv(self) -> str:
        if self._messages:
            return self._messages.pop(0)
        await asyncio.sleep(3600)
        raise AssertionError("unreachable")

    async def close(self) -> None:
        self.closed = True


def settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        stream_symbols=("BTC-USD",),
        enable_streaming=True,
    )


def tick_messages() -> list[str]:
    now = int(datetime.now(timezone.utc).timestamp() * 1000)
    return [
        '{"stream":"btcusdt@bookTicker","data":{"s":"BTCUSDT","b":"100.0","a":"100.1","E":%d}}'
        % now,
        '{"stream":"btcusdt@miniTicker","data":{"s":"BTCUSDT","c":"100.05","E":%d}}' % now,
    ]


async def test_stream_delivers_ticks_and_reports_health():
    manager = StreamManager(
        settings=settings(),
        providers=[FakeProvider()],
        connector=lambda url: FakeConnection(tick_messages()),
        idle_timeout=5.0,
    )
    async with manager.subscribe() as queue:
        manager.start()
        payload = await asyncio.wait_for(queue.get(), timeout=2.0)
        health = manager.health()
        await manager.stop()

    assert payload["symbol"] == "BTC-USD"
    assert payload["exchange"] == "binance"
    assert payload["data_status"] == "live"
    assert health.connected
    assert health.messages >= 1
    assert health.status == "connected"


async def test_reconnects_after_silent_feed():
    calls = {"n": 0}

    def connector(url: str) -> FakeConnection:
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeConnection(tick_messages())
        return FakeConnection([])

    manager = StreamManager(
        settings=settings(),
        providers=[FakeProvider()],
        connector=connector,
        idle_timeout=0.02,
        backoff_base=0.001,
        backoff_max=0.01,
    )
    manager.start()
    try:
        for _ in range(200):
            if manager.health().reconnects >= 1:
                break
            await asyncio.sleep(0.01)
        health = manager.health()
    finally:
        await manager.stop()

    assert health.reconnects >= 1
    assert health.errors >= 1
    assert calls["n"] >= 2


async def test_host_failover_on_geo_block():
    def connector(url: str):
        if "stream.one" in url:
            raise Exception("server rejected WebSocket connection: HTTP 451")
        return FakeConnection([])

    manager = StreamManager(
        settings=settings(),
        providers=[FakeProvider()],
        connector=connector,
        idle_timeout=5.0,
    )
    manager.start()
    try:
        for _ in range(200):
            if manager.health().url and "stream.two" in manager.health().url:
                break
            await asyncio.sleep(0.01)
        health = manager.health()
    finally:
        await manager.stop()

    assert health.url is not None and "stream.two" in health.url
    assert health.connected


async def test_tick_is_keyed_by_canonical_symbol_before_catalogue_loads():
    """Regression: Binance returns BTCUSDT; ticks must land under BTC-USD even
    when the instrument catalogue has not been fetched yet."""

    class Uncatalogued(FakeProvider):
        def to_canonical_symbol(self, exchange_symbol: str) -> str:
            return exchange_symbol.upper()

    manager = StreamManager(
        settings=settings(),
        providers=[Uncatalogued()],
        connector=lambda url: FakeConnection(tick_messages()),
        idle_timeout=5.0,
    )
    async with manager.subscribe() as queue:
        manager.start()
        payload = await asyncio.wait_for(queue.get(), timeout=2.0)
        latest = manager.latest("BTC-USD")
        await manager.stop()

    assert payload["symbol"] == "BTC-USD"
    assert latest is not None and latest.symbol == "BTC-USD"
    assert manager.latest_all()[0].symbol == "BTC-USD"


async def test_disabled_when_no_stream_urls():
    class NoStream(FakeProvider):
        stream_urls = ()

    manager = StreamManager(settings=settings(), providers=[NoStream()])
    manager.start()
    health = manager.health()
    assert not manager.enabled
    assert health.status == "disabled"


def test_stream_tick_data_status_live_vs_delayed():
    now = datetime.now(timezone.utc)
    live = StreamTick(
        symbol="BTC-USD",
        exchange="binance",
        exchange_symbol="BTCUSDT",
        bid=100.0,
        ask=100.1,
        last=100.05,
        spread_bps=1.0,
        event_time=now,
        received_at=now,
    )
    delayed = StreamTick(
        symbol="BTC-USD",
        exchange="binance",
        exchange_symbol="BTCUSDT",
        bid=100.0,
        ask=100.1,
        last=100.05,
        spread_bps=1.0,
        event_time=now - timedelta(seconds=STALE_TICK_SECONDS + 5),
        received_at=now,
    )
    assert live.data_status == "live"
    assert delayed.data_status == "delayed"
