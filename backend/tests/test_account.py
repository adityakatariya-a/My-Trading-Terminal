from __future__ import annotations

from tests.conftest import register_and_login


def test_capital_and_settings_roundtrip(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]

    capital = client.get("/api/v1/account/capital", headers=auth)
    assert capital.status_code == 200
    body = capital.json()
    assert body["capital_minor"] == 5_000_000
    assert body["currency"] == "INR"
    version = body["version"]

    updated = client.put(
        "/api/v1/account/capital", headers=auth, json={"capital_minor": 8_000_000}
    )
    assert updated.status_code == 200
    assert updated.json()["capital_minor"] == 8_000_000
    assert updated.json()["version"] > version

    settings = client.get("/api/v1/account/settings", headers=auth)
    assert settings.status_code == 200
    assert settings.json()["capital_minor"] == 8_000_000

    patched = client.put(
        "/api/v1/account/settings",
        headers=auth,
        json={"risk_per_trade_bps": 75, "kill_switch": True},
    )
    assert patched.status_code == 200
    assert patched.json()["risk_per_trade_bps"] == 75
    assert patched.json()["kill_switch"] is True


def test_settings_validation(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.put(
        "/api/v1/account/settings", headers=auth, json={"risk_per_trade_bps": 0}
    )
    assert response.status_code == 422
