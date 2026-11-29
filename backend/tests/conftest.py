from __future__ import annotations

import asyncio
import math
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import Settings
from app.main import create_app
from app.models import Base
from app.schemas import TIMEFRAMES, Candle, CandleSeries, DataStatus, TickerQuote
from app.services.bootstrap import ensure_seed_data
from app.timeutils import utcnow


class FakeMarketService:
    """Deterministic, offline market data for integration tests."""

    provider_names = ["fake"]

    def __init__(self) -> None:
        self.fail = False

    async def get_candles(self, symbol: str, timeframe: str, limit: int) -> CandleSeries:
        if self.fail:
            from app.errors import MarketDataUnavailable

            raise MarketDataUnavailable(details={"symbol": symbol})
        seconds = TIMEFRAMES.get(timeframe, 900)
        count = min(max(limit, 80), 240)
        now = utcnow()
        candles: list[Candle] = []
        previous = 100.0
        for index in range(count):
            close = 100 + index * 0.08 + math.sin(index / 7) * 0.4
            open_price = previous
            volume = 10 + (8 if index >= count - 5 else 0)
            candles.append(
                Candle(
                    open_time=now - timedelta(seconds=seconds * (count - index)),
                    open=open_price,
                    high=max(open_price, close) + 0.2,
                    low=min(open_price, close) - 0.2,
                    close=close,
                    volume=volume,
                    is_final=True,
                )
            )
            previous = close
        return CandleSeries(
            symbol=symbol.upper(),
            timeframe=timeframe,
            timeframe_seconds=seconds,
            provider="fake",
            data_status=DataStatus.LIVE,
            fetched_at=now,
            candles=candles,
        )

    async def get_ticker(self, symbol: str) -> TickerQuote:
        now = utcnow()
        return TickerQuote(
            symbol=symbol.upper(),
            provider="fake",
            data_status=DataStatus.LIVE,
            fetched_at=now,
            bid=119.9,
            ask=120.0,
            last=119.95,
            spread=0.1,
            spread_bps=8.3,
        )

    def watchlist(self) -> list[str]:
        return ["BTC-USD", "ETH-USD"]

    async def stored_provider_states(self) -> list:
        return []

    async def live_provider_states(self) -> list:
        return []


def _prepare_database(url: str) -> async_sessionmaker:
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def setup() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        await ensure_seed_data(factory)
        await engine.dispose()

    asyncio.run(setup())
    return factory


@pytest.fixture
def test_env(tmp_path):
    db_path = tmp_path / "test.db"
    url = f"sqlite+aiosqlite:///{db_path}"
    session_factory = _prepare_database(url)
    settings = Settings(
        database_url=url,
        engine_api_token=None,
        enable_background_tasks=False,
        jwt_secret="test-secret-key-not-for-production",
    )
    app = create_app(settings)
    app.state.settings = settings
    app.state.session_factory = session_factory
    app.state.market_service = FakeMarketService()
    client = TestClient(app)
    try:
        yield client, app, session_factory
    finally:
        client.close()


def register_and_login(client: TestClient, email: str = "trader@example.com") -> dict:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Passw0rd!", "display_name": "Trader"},
    )
    assert response.status_code == 201, response.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "Passw0rd!"},
    )
    assert login.status_code == 200, login.text
    body = login.json()
    return {
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
        "user": body["user"],
    }
