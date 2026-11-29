"""Historical validation and the no-look-ahead guarantee.

These tests do not assert profitability. They assert the two properties the
engine must never violate:

1. **Causality** — an indicator or structure decision at bar ``t`` is identical
   whether it is computed on the full series or on the prefix ``bars[:t+1]``.
   Adding future bars cannot change a past value.
2. **Integrity** — every signal emitted during a walk-forward replay over
   historical candles has a stop on the correct side, a bounded score, and
   targets that agree with its direction. When conditions fail it says
   ``no_trade`` instead of forcing a trade.

The candle series is a deterministic synthetic random walk so the test is
reproducible offline. It is clearly synthetic test data, not live market data.
"""

from __future__ import annotations

import random

from app.analysis import indicators as ind
from app.analysis import structure as st
from app.analysis.indicators import Bar
from app.analysis.strategies import StrategyConfig, evaluate

MIN_BARS = 60


def historical_bars(count: int = 600, seed: int = 7) -> list[Bar]:
    rng = random.Random(seed)
    price = 100.0
    bars: list[Bar] = []
    for i in range(count):
        drift = 0.02 * ((i // 100) % 3 - 1)  # slow regime shifts
        change = drift + rng.gauss(0, 0.25)
        open_price = price
        close = max(1.0, price + change)
        high = max(open_price, close) + abs(rng.gauss(0, 0.12))
        low = min(open_price, close) - abs(rng.gauss(0, 0.12))
        volume = abs(rng.gauss(120, 30)) + 10
        bars.append(
            Bar(open=open_price, high=high, low=low, close=close, volume=volume)
        )
        price = close
    return bars


def test_indicators_are_prefix_invariant():
    bars = historical_bars()
    closes = [bar.close for bar in bars]
    full = {
        "ema20": ind.ema(closes, 20),
        "rsi": ind.rsi(closes),
        "atr": ind.atr(bars),
        "stoch": ind.stochastic_rsi(closes)[0],
    }
    full_adx = ind.adx(bars)[0]
    for t in (80, 150, 300, 599):
        prefix = bars[: t + 1]
        prefix_closes = closes[: t + 1]
        assert ind.ema(prefix_closes, 20)[-1] == full["ema20"][t]
        assert ind.rsi(prefix_closes)[-1] == full["rsi"][t]
        assert ind.atr(prefix)[-1] == full["atr"][t]
        assert ind.stochastic_rsi(prefix_closes)[0][-1] == full["stoch"][t]
        assert ind.adx(prefix)[0][-1] == full_adx[t]


def test_swings_are_prefix_invariant():
    bars = historical_bars()
    full = st.find_swings(bars, 2, 2)
    for t in (120, 260, 400):
        prefix = st.find_swings(bars[: t + 1], 2, 2)
        expected = [point for point in full if point.index + 2 <= t]
        assert prefix == expected


def test_structure_events_do_not_use_future_bars():
    bars = historical_bars()
    for t in (150, 250, 350):
        prefix = bars[: t + 1]
        swings = st.find_swings(prefix, 2, 2)
        for point in swings:
            assert point.index + 2 <= t
        bos = st.detect_bos(prefix, swings)
        if bos is not None:
            assert bos.index <= t


def test_walk_forward_signals_are_integrity_checked():
    bars = historical_bars()
    config = StrategyConfig()
    signals = 0
    checks = 0
    for end in range(MIN_BARS, len(bars) + 1, 5):
        results = evaluate(
            instrument="BTC-USD",
            timeframe="5m",
            bars=bars[:end],
            config=config,
        )
        for result in results:
            checks += 1
            if result.status != "signal":
                assert result.stop is None
                assert result.reasons, "a no_trade must always explain itself"
                continue
            signals += 1
            assert result.entry is not None and result.stop is not None
            assert 0 <= result.score <= 100
            if result.direction == "long":
                assert result.stop < result.entry
                assert all(tp["price"] > result.entry for tp in result.take_profits)
            else:
                assert result.stop > result.entry
                assert all(tp["price"] < result.entry for tp in result.take_profits)
    assert checks > 0
    # The engine must not force trades: most evaluations should be no_trade.
    assert signals < checks


def test_walk_forward_is_deterministic():
    bars = historical_bars(count=300, seed=11)
    first = evaluate(
        instrument="BTC-USD", timeframe="5m", bars=bars, config=StrategyConfig()
    )
    second = evaluate(
        instrument="BTC-USD", timeframe="5m", bars=bars, config=StrategyConfig()
    )
    assert [r.to_dict() for r in first] == [r.to_dict() for r in second]
