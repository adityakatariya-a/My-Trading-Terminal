from __future__ import annotations

from tests.conftest import register_and_login


def test_position_size_math(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/risk/position-size",
        headers=auth,
        json={"direction": "long", "entry": 100, "stop": 99},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["risk_amount_minor"] == 25_000
    assert body["size"] > 0
    assert body["notional_minor"] > 0
    assert body["fees_minor"] > 0
    assert body["total_risk_minor"] == body["risk_amount_minor"] + body["fees_minor"]


def test_position_size_rejects_wrong_stop_side(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/risk/position-size",
        headers=auth,
        json={"direction": "long", "entry": 100, "stop": 101},
    )
    assert response.status_code == 422


def test_validate_trade_flags_kill_switch(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    client.put(
        "/api/v1/account/settings", headers=auth, json={"kill_switch": True}
    )
    response = client.post(
        "/api/v1/risk/validate",
        headers=auth,
        json={
            "symbol": "BTC-USD",
            "direction": "long",
            "entry": 100,
            "stop": 99,
            "size": 1,
            "score": 80,
            "net_edge_bps": 60,
            "spread_bps": 2,
            "rr": 2.0,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["approved"] is False
    assert body["kill_switch"] is True
    assert any(v["code"] == "KILL_SWITCH" for v in body["violations"])


def test_validate_trade_approves_clean_trade(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/risk/validate",
        headers=auth,
        json={
            "symbol": "BTC-USD",
            "direction": "long",
            "entry": 100,
            "stop": 99,
            "size": 1,
            "score": 80,
            "net_edge_bps": 60,
            "spread_bps": 2,
            "rr": 2.0,
        },
    )
    assert response.status_code == 200
    assert response.json()["approved"] is True
    assert response.json()["violations"] == []


def test_exposure_reflects_open_trade(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    opened = client.post(
        "/api/v1/paper/trades",
        headers=auth,
        json={
            "symbol": "BTC-USD",
            "direction": "long",
            "timeframe": "15m",
            "entry": 100,
            "stop": 99,
            "take_profit_1": 101.2,
            "take_profit_2": 102.1,
            "take_profit_3": 103,
            "size": 1,
        },
    )
    assert opened.status_code == 201, opened.text

    exposure = client.get("/api/v1/risk/exposure", headers=auth)
    assert exposure.status_code == 200
    body = exposure.json()
    assert body["open_positions"] == 1
    assert body["exposure_minor"] > 0
    assert body["by_symbol"][0]["symbol"] == "BTC-USD"


def _evaluate(client, headers, **overrides):
    payload = {
        "symbol": "BTC-USD",
        "direction": "long",
        "entry": 100,
        "stop": 99,
    }
    payload.update(overrides)
    return client.post("/api/v1/risk/evaluate", headers=headers, json=payload)


def test_evaluate_returns_full_plan(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _evaluate(client, auth)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["validation_status"] == "approved"
    assert body["stop_loss"] == 99.0
    assert body["position_size"] > 0
    assert body["tp1"] < body["tp2"] < body["tp3"]
    assert body["max_loss"] <= body["risk_amount"] + 0.01
    for key in (
        "entry",
        "stop_loss",
        "tp1",
        "tp2",
        "tp3",
        "risk_amount",
        "position_size",
        "estimated_fees",
        "estimated_slippage",
        "max_loss",
        "potential_profit",
        "risk_reward",
        "margin_required",
        "validation_status",
    ):
        assert key in body


def test_evaluate_derives_structural_stop(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _evaluate(client, auth, stop=None, swing_low=95, atr=2)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["stop_loss"] == 94.5
    assert body["validation_status"] == "approved"


def test_evaluate_missing_stop_is_rejected(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _evaluate(client, auth, stop=None, use_structure_stop=False)
    body = response.json()
    assert body["validation_status"] == "rejected"
    assert any(v["code"] == "STOP_MISSING" for v in body["violations"])


def test_evaluate_rejects_low_rr(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _evaluate(
        client,
        auth,
        take_profit_1=100.5,
        take_profit_2=101,
        take_profit_3=101.5,
    )
    body = response.json()
    assert body["validation_status"] == "rejected"
    assert any(v["code"] == "RR_BELOW_MIN" for v in body["violations"])


def test_evaluate_rejects_oversized_position(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = _evaluate(client, auth, size=100)
    body = response.json()
    assert body["validation_status"] == "rejected"
    assert any(
        v["code"] == "POSITION_SIZE_EXCEEDS_RISK" for v in body["violations"]
    )
