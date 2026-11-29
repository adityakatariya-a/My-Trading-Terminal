"""Multi-timeframe alignment and gating."""

from __future__ import annotations

import math

from app.analysis.indicators import Bar
from app.analysis.mtf import (
    CONFIRMATION_TIMEFRAMES,
    REQUIRED_TIMEFRAMES,
    analyse_mtf,
    timeframe_bias,
)
from app.analysis.strategies import StrategyConfig


def series_bars(
    n: int = 120,
    *,
    base: float = 100.0,
    drift: float = 0.06,
    amp: float = 0.8,
    period: float = 9.0,
    last_vol: float = 200.0,
) -> list[Bar]:
    out: list[Bar] = []
    previous = base
    for i in range(n):
        close = base + i * drift + math.sin(i / period) * amp
        volume = last_vol if i >= n - 1 else 100.0
        out.append(
            Bar(
                open=previous,
                high=max(previous, close) + 0.08,
                low=min(previous, close) - 0.08,
                close=close,
                volume=volume,
            )
        )
        previous = close
    return out


def flat_bars(n: int = 120) -> list[Bar]:
    return [Bar(open=100.0, high=100.1, low=99.9, close=100.0, volume=80.0) for _ in range(n)]


def pullback_setup_bars() -> list[Bar]:
    closes = [100 + i * 0.06 + math.sin(i / 9) * 0.8 for i in range(120)]
    for k in range(1, 4):
        closes[-k] -= 0.5 * k
    out: list[Bar] = []
    previous = closes[0]
    for index, close in enumerate(closes):
        volume = 200.0 if index >= len(closes) - 1 else 100.0
        out.append(
            Bar(
                open=previous,
                high=max(previous, close) + 0.08,
                low=min(previous, close) - 0.08,
                close=close,
                volume=volume,
            )
        )
        previous = close
    return out


def aligned_long() -> dict[str, list[Bar]]:
    return {
        "1h": series_bars(drift=0.10, amp=0.9),
        "15m": series_bars(drift=0.08),
        "5m": pullback_setup_bars(),
        "3m": series_bars(drift=0.06),
        "1m": series_bars(drift=0.05),
    }


def test_all_timeframes_aligned_produces_long_setup():
    outcome = analyse_mtf(
        instrument="BTC-USD",
        bars_by_timeframe=aligned_long(),
        config=StrategyConfig(),
    )
    assert outcome.decision == "long_setup"
    assert outcome.bias == "long"
    assert outcome.alignment == 100
    assert outcome.signal is not None
    assert outcome.signal.direction == "long"
    assert outcome.score == outcome.signal.score


def test_missing_timeframe_is_reported_not_invented():
    data = aligned_long()
    data.pop("1h")
    outcome = analyse_mtf(
        instrument="BTC-USD", bars_by_timeframe=data, config=StrategyConfig()
    )
    assert outcome.decision == "no_trade"
    assert outcome.reasons[0]["code"] == "MISSING_TIMEFRAME"
    assert "1h" in outcome.reasons[0]["detail"]


def test_conflicting_bias_blocks_trade():
    data = aligned_long()
    data["15m"] = series_bars(drift=-0.08)  # downtrend against the 1h
    outcome = analyse_mtf(
        instrument="BTC-USD", bars_by_timeframe=data, config=StrategyConfig()
    )
    assert outcome.decision == "no_trade"
    assert any(reason["code"] in {"MTF_CONFLICT", "NO_DIRECTIONAL_BIAS"} for reason in outcome.reasons)


def test_neutral_context_blocks_trade():
    data = {tf: flat_bars() for tf in REQUIRED_TIMEFRAMES}
    outcome = analyse_mtf(
        instrument="BTC-USD", bars_by_timeframe=data, config=StrategyConfig()
    )
    assert outcome.decision == "no_trade"
    assert outcome.reasons[0]["code"] == "NO_DIRECTIONAL_BIAS"


def test_low_alignment_blocks_trade():
    data = aligned_long()
    for timeframe in ("5m", "3m", "1m"):
        data[timeframe] = series_bars(drift=-0.12)
    outcome = analyse_mtf(
        instrument="BTC-USD", bars_by_timeframe=data, config=StrategyConfig()
    )
    assert outcome.decision == "no_trade"
    assert any(reason["code"] == "MTF_ALIGNMENT_LOW" for reason in outcome.reasons)


def test_no_signal_when_setup_timeframe_fails():
    data = aligned_long()
    data["5m"] = [Bar(open=100.0, high=100.1, low=99.9, close=100.0, volume=50.0) for _ in range(120)]
    outcome = analyse_mtf(
        instrument="BTC-USD", bars_by_timeframe=data, config=StrategyConfig()
    )
    assert outcome.decision == "no_trade"
    assert outcome.reasons
    assert outcome.bias == "long"


def test_timeframe_bias_classification():
    long_view = timeframe_bias(series_bars(drift=0.2), "15m", StrategyConfig())
    short_view = timeframe_bias(series_bars(drift=-0.2), "15m", StrategyConfig())
    flat_view = timeframe_bias(flat_bars(), "15m", StrategyConfig())
    assert long_view.bias == "long"
    assert short_view.bias == "short"
    assert flat_view.bias == "neutral"


def test_confirmation_timeframes_are_declared():
    assert CONFIRMATION_TIMEFRAMES == ("3m", "1m")
