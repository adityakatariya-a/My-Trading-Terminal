from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta

from app.models import AnalysisResult
from app.timeutils import utcnow
from tests.conftest import register_and_login


def _setup_payload() -> dict:
    return {
        "direction": "long",
        "strategy": "ema_pullback",
        "strategy_label": "EMA pullback",
        "entry": 100.0,
        "stop": 99.0,
        "take_profits": [
            {"label": "TP1", "price": 101.2, "rr": 1.2, "size_pct": 50},
            {"label": "TP2", "price": 102.1, "rr": 2.1, "size_pct": 30},
            {"label": "TP3", "price": 103.0, "rr": 3.0, "size_pct": 20},
        ],
        "size": 10.0,
        "score": 82,
        "net_edge_bps": 55.0,
        "cost_bps": 124.0,
        "invalidation": "Close below 99 invalidates.",
        "expires_at": (utcnow() + timedelta(minutes=30)).isoformat(),
    }


def _insert_analysis(session_factory, user_id: str) -> str:
    async def insert() -> str:
        async with session_factory() as session:
            result = AnalysisResult(
                user_id=uuid.UUID(user_id),
                symbol="BTC-USD",
                timeframe="15m",
                decision="long_setup",
                score=82,
                reference_price=100,
                indicators=[],
                structure=[],
                levels=[],
                setup=_setup_payload(),
                no_trade_reasons=[],
                provider="fake",
                data_status="live",
                data_snapshot_hash="sha256:test",
                engine_version="0.2.0",
                indicator_set_version="1.0.0",
                as_of=utcnow(),
            )
            session.add(result)
            await session.commit()
            return str(result.id)

    return asyncio.run(insert())


def test_create_signal_from_analysis(test_env):
    client, _, session_factory = test_env
    auth = register_and_login(client)
    analysis_id = _insert_analysis(session_factory, auth["user"]["id"])

    response = client.post(
        "/api/v1/signals", headers=auth["headers"], json={"analysis_id": analysis_id}
    )
    assert response.status_code == 201, response.text
    signal = response.json()
    assert signal["direction"] == "long"
    assert signal["entry"] == 100.0
    assert signal["stop"] == 99.0
    assert signal["status"] == "active"

    listing = client.get("/api/v1/signals", headers=auth["headers"])
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    patched = client.patch(
        f"/api/v1/signals/{signal['id']}/status",
        headers=auth["headers"],
        json={"status": "executed", "reason": "filled at entry"},
    )
    assert patched.status_code == 200
    assert patched.json()["status"] == "executed"


def test_create_explicit_signal(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/signals",
        headers=auth,
        json={
            "symbol": "ETH-USD",
            "direction": "short",
            "timeframe": "5m",
            "entry": 2000,
            "stop": 2010,
            "take_profit_1": 1985,
            "take_profit_2": 1970,
            "take_profit_3": 1955,
            "size": 1.5,
            "score": 70,
            "invalidation": "Close above 2010 invalidates.",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["direction"] == "short"


def test_explicit_signal_rejects_wrong_stop_side(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/signals",
        headers=auth,
        json={
            "symbol": "ETH-USD",
            "direction": "long",
            "timeframe": "5m",
            "entry": 2000,
            "stop": 2010,
            "take_profit_1": 2020,
            "take_profit_2": 2030,
            "take_profit_3": 2040,
            "size": 1.5,
            "score": 70,
            "invalidation": "bad",
        },
    )
    assert response.status_code == 422
