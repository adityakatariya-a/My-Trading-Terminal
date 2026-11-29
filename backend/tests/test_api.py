from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.errors import MarketDataUnavailable
from app.main import create_app
from app.schemas import Candle, CandleSeries, DataStatus, TickerQuote
from app.timeutils import utcnow

TOKEN = "test-token"


class FakeService:
    def __init__(self) -> None:
        self.fail = False

    async def get_candles(self, symbol, timeframe, limit):
        if self.fail:
            raise MarketDataUnavailable(details={"symbol": symbol})
        now = utcnow()
        candles = [
            Candle(
                open_time=now - timedelta(minutes=limit - index),
                open=100,
                high=101,
                low=99,
                close=100.5,
                volume=5,
                is_final=True,
            )
            for index in range(min(limit, 3))
        ]
        return CandleSeries(
            symbol=symbol,
            timeframe=timeframe,
            timeframe_seconds=60,
            provider="coinbase",
            data_status=DataStatus.LIVE,
            fetched_at=now,
            candles=candles,
        )

    async def get_ticker(self, symbol):
        now = utcnow()
        return TickerQuote(
            symbol=symbol,
            provider="coinbase",
            data_status=DataStatus.LIVE,
            fetched_at=now,
            bid=100.0,
            ask=100.1,
            last=100.05,
            spread=0.1,
            spread_bps=9.99,
        )

    def watchlist(self):
        return ["BTC-USD", "ETH-USD"]


def make_client() -> tuple[TestClient, FakeService]:
    settings = Settings(
        database_url="postgresql://localhost/test",
        engine_api_token=TOKEN,
    )
    app = create_app(settings)
    service = FakeService()
    app.state.market_service = service
    app.state.settings = settings
    return TestClient(app), service


def auth() -> dict[str, str]:
    return {"x-engine-token": TOKEN}


def test_requires_engine_token():
    client, _ = make_client()
    response = client.get("/api/v1/market/watchlist")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_watchlist_requires_auth_and_returns_symbols():
    client, _ = make_client()
    response = client.get("/api/v1/market/watchlist", headers=auth())
    assert response.status_code == 200
    assert response.json()["symbols"] == ["BTC-USD", "ETH-USD"]
    assert response.json()["source"] == "configured"


def test_candles_returns_provenance():
    client, _ = make_client()
    response = client.get(
        "/api/v1/market/candles?symbol=BTC-USD&timeframe=1m&limit=20", headers=auth()
    )
    assert response.status_code == 200
    body = response.json()
    assert body["data_status"] == "live"
    assert body["provider"] == "coinbase"
    assert len(body["candles"]) == 3


def test_ticker_returns_spread():
    client, _ = make_client()
    response = client.get("/api/v1/market/ticker?symbol=BTC-USD", headers=auth())
    assert response.status_code == 200
    assert response.json()["spread_bps"] == pytest.approx(9.99)


def test_unavailable_maps_to_503_without_dummy_data():
    client, service = make_client()
    service.fail = True
    response = client.get(
        "/api/v1/market/candles?symbol=BTC-USD&timeframe=1m&limit=20", headers=auth()
    )
    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "MARKET_DATA_UNAVAILABLE"
    assert body["data_status"] == "unavailable"
    assert "candles" not in body
