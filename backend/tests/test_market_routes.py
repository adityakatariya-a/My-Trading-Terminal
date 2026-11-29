"""Route-level tests for the Phase 4 market endpoints and WebSocket feed."""

from __future__ import annotations

from contextlib import asynccontextmanager

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import create_app
from app.schemas import (
    ConnectionHealthRead,
    DataStatus,
    MarketOverviewRead,
    MarketPairRead,
    MarketPairsRead,
    MarketQuoteRead,
    MarketStatusRead,
    ProviderStatusRead,
    ReferenceCoinRead,
    ReferenceListRead,
)
from app.services.streaming import StreamTick
from app.timeutils import utcnow


def quote() -> MarketQuoteRead:
    return MarketQuoteRead(
        symbol="BTC-USD",
        exchange="binance",
        exchange_symbol="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        last=100.05,
        bid=100.0,
        ask=100.1,
        spread=0.1,
        spread_bps=9.99,
        data_status=DataStatus.LIVE,
        is_realtime=True,
        source="websocket",
        fetched_at=utcnow(),
        age_seconds=0.1,
        notes=["Quoted in USDT, used as a USD proxy — not a USD pair."],
    )


class FakeEngine:
    async def overview(self, symbols=None) -> MarketOverviewRead:
        return MarketOverviewRead(
            generated_at=utcnow(),
            quotes=[quote()],
            unavailable=[],
            stream_enabled=True,
        )

    async def pairs(self, *, limit: int = 500) -> MarketPairsRead:
        return MarketPairsRead(
            exchange="binance",
            fetched_at=utcnow(),
            pairs=[
                MarketPairRead(
                    symbol="BTC-USDT",
                    exchange_symbol="BTCUSDT",
                    base_asset="BTC",
                    quote_asset="USDT",
                    exchange="binance",
                    status="TRADING",
                )
            ],
        )

    async def reference(self, *, limit: int = 50) -> ReferenceListRead:
        return ReferenceListRead(
            source="coingecko",
            fetched_at=utcnow(),
            coins=[
                ReferenceCoinRead(
                    coingecko_id="bitcoin",
                    symbol="BTC",
                    name="Bitcoin",
                    price_usd=60000.0,
                    fetched_at=utcnow(),
                    data_status=DataStatus.DELAYED,
                )
            ],
        )

    async def status(self, *, probe: bool = False) -> MarketStatusRead:
        return MarketStatusRead(
            generated_at=utcnow(),
            streaming_enabled=True,
            connections=[
                ConnectionHealthRead(
                    provider="binance",
                    kind="websocket",
                    status="connected",
                    connected=True,
                    reconnects=0,
                    messages=3,
                    errors=0,
                )
            ],
            providers=[
                ProviderStatusRead(
                    provider="binance",
                    kind="exchange",
                    status="ok",
                    supported_timeframes=["1m", "3m", "5m", "15m", "1h"],
                )
            ],
        )


class FakeStream:
    enabled = True

    def latest_all(self) -> list[StreamTick]:
        now = utcnow()
        return [
            StreamTick(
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
        ]

    @asynccontextmanager
    async def subscribe(self, maxsize: int = 100):
        import asyncio

        queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        yield queue


@pytest.fixture
def client():
    settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        engine_api_token=None,
        enable_background_tasks=False,
        enable_streaming=False,
    )
    app = create_app(settings)
    app.state.settings = settings
    app.state.market_engine = FakeEngine()
    app.state.stream = FakeStream()
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()


def test_overview_route(client):
    response = client.get("/api/v1/market/overview")
    assert response.status_code == 200
    body = response.json()
    assert body["quotes"][0]["source"] == "websocket"
    assert body["quotes"][0]["quote_asset"] == "USDT"
    assert body["quotes"][0]["data_status"] == "live"


def test_pairs_route(client):
    response = client.get("/api/v1/market/pairs?limit=10")
    assert response.status_code == 200
    assert response.json()["pairs"][0]["symbol"] == "BTC-USDT"


def test_reference_route_is_delayed(client):
    response = client.get("/api/v1/market/reference")
    assert response.status_code == 200
    body = response.json()
    assert body["data_status"] == "delayed"
    assert body["coins"][0]["data_status"] == "delayed"


def test_status_route(client):
    response = client.get("/api/v1/market/status")
    assert response.status_code == 200
    body = response.json()
    assert body["connections"][0]["connected"] is True
    assert body["providers"][0]["provider"] == "binance"


def test_live_route_returns_ticks(client):
    response = client.get("/api/v1/market/live")
    assert response.status_code == 200
    ticks = response.json()
    assert ticks[0]["symbol"] == "BTC-USD"
    assert ticks[0]["data_status"] == "live"


def test_stream_route_is_event_stream(client):
    with client.stream("GET", "/api/v1/market/stream") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")


def test_stream_route_disabled_returns_503(client):
    class Disabled(FakeStream):
        enabled = False

    client.app.state.stream = Disabled()
    response = client.get("/api/v1/market/stream")
    assert response.status_code == 503


def test_ws_rejects_bad_token():
    settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        engine_api_token="secret-token",
        enable_background_tasks=False,
        enable_streaming=False,
    )
    app = create_app(settings)
    app.state.settings = settings
    app.state.stream = FakeStream()
    test_client = TestClient(app)
    try:
        with pytest.raises(WebSocketDisconnect) as info:
            with test_client.websocket_connect("/ws/v1/prices?token=wrong"):
                pass
        assert info.value.code == 4401
    finally:
        test_client.close()


def test_ws_accepts_valid_token():
    settings = Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        engine_api_token="secret-token",
        enable_background_tasks=False,
        enable_streaming=False,
    )
    app = create_app(settings)
    app.state.settings = settings
    app.state.stream = FakeStream()
    test_client = TestClient(app)
    try:
        with test_client.websocket_connect("/ws/v1/prices?token=secret-token") as ws:
            payload = ws.receive_json()
        assert payload["symbol"] == "BTC-USD"
    finally:
        test_client.close()
