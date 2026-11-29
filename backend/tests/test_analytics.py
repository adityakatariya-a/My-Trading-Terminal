from __future__ import annotations

from tests.conftest import register_and_login


def _open_and_close(client, headers, symbol, exit_price):
    opened = client.post(
        "/api/v1/paper/trades",
        headers=headers,
        json={
            "symbol": symbol,
            "direction": "long",
            "timeframe": "15m",
            "entry": 100,
            "stop": 99,
            "take_profit_1": 101,
            "take_profit_2": 102,
            "take_profit_3": 103,
            "size": 2.0,
        },
    )
    assert opened.status_code == 201, opened.text
    trade = opened.json()
    closed = client.post(
        f"/api/v1/paper/trades/{trade['id']}/close",
        headers=headers,
        json={"exit_price": exit_price},
    )
    assert closed.status_code == 200, closed.text
    return closed.json()


def test_analytics_summary(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]

    winner = _open_and_close(client, auth, "BTC-USD", 103)
    loser = _open_and_close(client, auth, "ETH-USD", 99.5)
    assert winner["realised_pnl_minor"] > 0
    assert loser["realised_pnl_minor"] < 0

    response = client.get("/api/v1/analytics", headers=auth)
    assert response.status_code == 200, response.text
    body = response.json()
    overall = body["periods"][0]
    assert overall["period"] == "all"
    assert overall["trades"] == 2
    assert overall["wins"] == 1
    assert overall["losses"] == 1
    assert overall["win_rate"] == 50.0
    assert overall["net_pnl_minor"] == (
        winner["realised_pnl_minor"] + loser["realised_pnl_minor"]
    )
    assert len(body["equity_curve"]) == 2
    assert body["by_strategy"][0]["trades"] == 2


def test_analytics_empty(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.get("/api/v1/analytics", headers=auth)
    assert response.status_code == 200
    body = response.json()
    assert body["periods"][0]["trades"] == 0
    assert body["equity_curve"] == []
