from __future__ import annotations

from tests.conftest import register_and_login


def test_catalogue_seeded(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.get("/api/v1/instruments", headers=auth)
    assert response.status_code == 200
    symbols = {row["symbol"] for row in response.json()}
    assert {"BTC-USD", "ETH-USD"} <= symbols


def test_search_instruments(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.get("/api/v1/instruments/search?q=btc", headers=auth)
    assert response.status_code == 200
    assert [row["symbol"] for row in response.json()] == ["BTC-USD"]


def test_snapshot_and_candles(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]

    snapshot = client.get("/api/v1/instruments/BTC-USD/snapshot", headers=auth)
    assert snapshot.status_code == 200
    assert snapshot.json()["symbol"] == "BTC-USD"
    assert snapshot.json()["data_status"] in {"live", "delayed", "historical"}

    candles = client.get(
        "/api/v1/instruments/BTC-USD/candles?timeframe=15m&limit=120", headers=auth
    )
    assert candles.status_code == 200
    body = candles.json()
    assert body["source"] in {"db", "engine"}
    assert len(body["candles"]) >= 60
