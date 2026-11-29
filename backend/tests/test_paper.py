from __future__ import annotations

from tests.conftest import register_and_login


def _open_long(client, headers, symbol="BTC-USD", size=2.0, entry=100.0, stop=99.0):
    return client.post(
        "/api/v1/paper/trades",
        headers=headers,
        json={
            "symbol": symbol,
            "direction": "long",
            "timeframe": "15m",
            "entry": entry,
            "stop": stop,
            "take_profit_1": entry * 1.01,
            "take_profit_2": entry * 1.02,
            "take_profit_3": entry * 1.03,
            "size": size,
        },
    )


def test_open_update_close_trade(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]

    opened = _open_long(client, auth)
    assert opened.status_code == 201, opened.text
    trade = opened.json()
    assert trade["status"] == "open"
    assert trade["risk_minor"] > 0

    updated = client.patch(
        f"/api/v1/paper/trades/{trade['id']}",
        headers=auth,
        json={"stop": 98.5, "notes": "trailing"},
    )
    assert updated.status_code == 200
    assert updated.json()["stop"] == 98.5

    closed = client.post(
        f"/api/v1/paper/trades/{trade['id']}/close",
        headers=auth,
        json={"exit_price": 103, "exit_reason": "take_profit"},
    )
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert body["status"] == "closed"
    assert body["exit_reason"] == "take_profit"
    assert body["realised_pnl_minor"] > 0
    assert body["r_multiple"] > 1.0


def test_close_is_idempotent_guard(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    trade = _open_long(client, auth).json()
    client.post(
        f"/api/v1/paper/trades/{trade['id']}/close",
        headers=auth,
        json={"exit_price": 101},
    )
    second = client.post(
        f"/api/v1/paper/trades/{trade['id']}/close",
        headers=auth,
        json={"exit_price": 102},
    )
    assert second.status_code == 409


def test_trade_rejects_excess_risk(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _open_long(client, auth, size=100.0)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "RISK_LIMIT_EXCEEDED"


def test_journal_entry(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    trade = _open_long(client, auth).json()

    created = client.post(
        "/api/v1/paper/journal",
        headers=auth,
        json={
            "trade_id": trade["id"],
            "notes": "Followed the plan.",
            "emotion": "calm",
            "rule_adherence": 5,
            "tags": ["discipline"],
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["trade_id"] == trade["id"]

    duplicate = client.post(
        "/api/v1/paper/journal",
        headers=auth,
        json={"trade_id": trade["id"], "notes": "Again."},
    )
    assert duplicate.status_code == 409

    listing = client.get("/api/v1/paper/journal", headers=auth)
    assert listing.status_code == 200
    assert len(listing.json()) == 1
