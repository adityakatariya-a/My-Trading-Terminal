from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.analysis.engine import GateConfig, RiskContext, analyse
from app.analysis.indicators import Bar
from tests.conftest import register_and_login


def _bars(count: int = 160, *, trend: float = 0.08, wobble: float = 0.4) -> list[Bar]:
    import math

    bars: list[Bar] = []
    previous = 100.0
    for index in range(count):
        close = 100 + index * trend + math.sin(index / 7) * wobble
        bars.append(
            Bar(
                open=previous,
                high=max(previous, close) + 0.2,
                low=min(previous, close) - 0.2,
                close=close,
                volume=10 + (8 if index >= count - 5 else 0),
            )
        )
        previous = close
    return bars


def _run(bars: list[Bar], gates: GateConfig, spread_bps: float = 1.0):
    return analyse(
        symbol="BTC-USD",
        timeframe="15m",
        bars=bars,
        provider="fake",
        data_status="live",
        spread_bps=spread_bps,
        gates=gates,
        risk=RiskContext(capital_minor=5_000_000, risk_per_trade_bps=50, fx_usd_inr=92.9),
        as_of=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_analysis_is_deterministic():
    bars = _bars()
    first = _run(bars, GateConfig())
    second = _run(bars, GateConfig())
    assert first.data_snapshot_hash == second.data_snapshot_hash
    assert first.decision == second.decision


def test_no_trade_when_costs_dominate():
    bars = _bars(trend=0.0, wobble=0.05)
    outcome = _run(bars, GateConfig())
    assert outcome.decision == "no_trade"
    assert outcome.no_trade_reasons


def test_setup_never_lacks_stop():
    bars = _bars()
    relaxed = GateConfig(min_score=0, min_net_edge_bps=-10_000, min_rr=0, max_spread_bps=10_000)
    outcome = _run(bars, relaxed)
    if outcome.setup is not None:
        setup = outcome.setup
        assert setup["stop"] > 0
        if setup["direction"] == "long":
            assert setup["stop"] < setup["entry"]
            assert all(tp["price"] > setup["entry"] for tp in setup["take_profits"])
        else:
            assert setup["stop"] > setup["entry"]
            assert all(tp["price"] < setup["entry"] for tp in setup["take_profits"])
        assert setup["size"] > 0


def test_run_analysis_endpoint(test_env):
    client, _, _ = test_env
    auth = register_and_login(client)["headers"]
    response = client.post(
        "/api/v1/analysis/run",
        headers=auth,
        json={"symbol": "BTC-USD", "timeframe": "15m", "limit": 150},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["decision"] in {"long_setup", "short_setup", "no_trade"}
    assert body["data_snapshot_hash"].startswith("sha256:")
    assert body["indicator_set_version"]
    if body["decision"] == "no_trade":
        assert body["no_trade_reasons"]

    history = client.get("/api/v1/analysis/history", headers=auth)
    assert history.status_code == 200
    assert len(history.json()) == 1

    detail = client.get(f"/api/v1/analysis/{body['id']}", headers=auth)
    assert detail.status_code == 200
    assert detail.json()["id"] == body["id"]
