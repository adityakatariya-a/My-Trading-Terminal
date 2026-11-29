"""Strategy A/B/C behaviour, invariants and hard filters."""

from __future__ import annotations

import math

from app.analysis.indicators import Bar
from app.analysis.setup_scoring import PHASE5_WEIGHTS
from app.analysis.strategies import (
    STRATEGY_A,
    STRATEGY_B,
    STRATEGY_C,
    StrategyConfig,
    build_context,
    evaluate,
)


def make(rows: list[tuple[float, float, float, float, float]]) -> list[Bar]:
    return [Bar(open=o, high=h, low=l, close=c, volume=v) for o, h, l, c, v in rows]


def bars_from_closes(closes: list[float], volumes: list[float] | None = None) -> list[Bar]:
    out: list[Bar] = []
    previous = closes[0]
    for index, close in enumerate(closes):
        volume = volumes[index] if volumes else 100.0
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


def trend_pullback_bars() -> list[Bar]:
    closes = [100 + i * 0.06 + math.sin(i / 9) * 0.8 for i in range(120)]
    for k in range(1, 4):
        closes[-k] -= 0.5 * k
    volumes = [100.0] * (len(closes) - 1) + [200.0]
    return bars_from_closes(closes, volumes)


def breakout_retest_bars() -> list[Bar]:
    rows: list[tuple[float, float, float, float, float]] = []
    for i in range(60):
        close = 100.0 + math.sin(i / 3) * 0.25
        rows.append((close, close + 0.2, close - 0.2, close, 100.0))
    rows.append((100.2, 101.6, 100.1, 101.3, 320.0))  # breakout
    rows.append((101.1, 101.2, 100.35, 100.9, 260.0))  # retest
    rows.append((100.9, 101.15, 100.7, 101.0, 210.0))  # hold
    return make(rows)


def support_rejection_bars() -> list[Bar]:
    rows: list[tuple[float, float, float, float, float]] = []
    for i in range(70):
        close = 100.4 + math.sin(i / 4) * 0.6
        rows.append((close, close + 0.25, close - 0.25, close, 120.0))
    rows.append((100.4, 100.5, 99.8, 99.9, 140.0))
    rows.append((99.9, 100.35, 99.4, 100.3, 220.0))
    return make(rows)


def flat_bars() -> list[Bar]:
    return [Bar(open=100.0, high=100.1, low=99.9, close=100.0, volume=50.0) for _ in range(120)]


def run(bars: list[Bar], config: StrategyConfig | None = None, strategy: str | None = None):
    return evaluate(
        instrument="BTC-USD",
        timeframe="5m",
        bars=bars,
        config=config or StrategyConfig(),
        strategies=[strategy] if strategy else None,
    )


def assert_signal_invariants(result) -> None:
    assert result.status == "signal"
    assert result.entry is not None and result.stop is not None
    assert result.direction in ("long", "short")
    assert result.entry_zone is not None
    assert len(result.take_profits) == 3
    assert 0 <= result.score <= 100
    assert sum(int(component["value"]) for component in result.score_components) == result.score
    assert sum(int(component["max"]) for component in result.score_components) == 100
    assert {component["label"] for component in result.score_components} == set(PHASE5_WEIGHTS)
    assert result.invalidation == result.stop
    assert result.expiry_conditions
    if result.direction == "long":
        assert result.stop < result.entry
        assert all(tp["price"] > result.entry for tp in result.take_profits)
    else:
        assert result.stop > result.entry
        assert all(tp["price"] < result.entry for tp in result.take_profits)


def test_strategy_a_ema_vwap_signal():
    result = run(trend_pullback_bars(), strategy=STRATEGY_A)[0]
    assert_signal_invariants(result)
    assert result.direction == "long"
    assert result.strategy == STRATEGY_A
    assert result.supporting_indicators


def test_strategy_b_breakout_retest_signal():
    result = run(breakout_retest_bars(), strategy=STRATEGY_B)[0]
    assert_signal_invariants(result)
    assert result.direction == "long"
    assert any("Retest" in item for item in result.supporting_indicators)


def test_strategy_c_support_rejection_signal():
    result = run(support_rejection_bars(), strategy=STRATEGY_C)[0]
    assert_signal_invariants(result)
    assert result.direction == "long"
    assert any("support" in item.lower() for item in result.supporting_indicators)


def test_flat_market_produces_no_trade_with_reasons():
    results = run(flat_bars())
    assert len(results) == 3
    for result in results:
        assert result.status == "no_trade"
        assert result.reasons
        assert result.stop is None and result.entry is None


def test_no_setup_is_reported_not_forced():
    # A market with no pullback/breakout/rejection must not invent a trade.
    bars = bars_from_closes([100 + i * 0.5 for i in range(120)])
    results = run(bars)
    assert all(result.status == "no_trade" for result in results)
    assert all(result.reasons for result in results)


def test_spread_filter_blocks_every_strategy():
    config = StrategyConfig(spread_bps=50.0, max_spread_bps=5.0)
    results = run(trend_pullback_bars(), config=config)
    for result in results:
        assert result.status == "no_trade"
        assert any(reason["code"] == "SPREAD_TOO_WIDE" for reason in result.reasons)


def test_liquidity_filter_blocks_every_strategy():
    config = StrategyConfig(min_dollar_volume=1_000_000_000)
    results = run(trend_pullback_bars(), config=config)
    for result in results:
        assert result.status == "no_trade"
        assert any(reason["code"] == "ILLIQUID" for reason in result.reasons)


def test_volatility_filter_blocks_every_strategy():
    config = StrategyConfig(max_atr_pct=0.0001)
    results = run(trend_pullback_bars(), config=config)
    for result in results:
        assert result.status == "no_trade"
        assert any(reason["code"] == "VOLATILITY_TOO_HIGH" for reason in result.reasons)


def test_insufficient_bars_blocks():
    config = StrategyConfig(min_bars=200)
    results = run(trend_pullback_bars(), config=config)
    for result in results:
        assert any(reason["code"] == "INSUFFICIENT_DATA" for reason in result.reasons)


def test_strategy_c_requires_relevant_level():
    # A clean trend with no nearby confirmed level must not fake a reversal.
    bars = bars_from_closes([100 + i * 0.4 for i in range(120)])
    result = run(bars, strategy=STRATEGY_C)[0]
    assert result.status == "no_trade"
    assert result.reasons[0]["code"] in {"NO_LEVEL", "NO_REJECTION"}


def test_context_exposes_all_required_indicators():
    ctx = build_context(
        instrument="BTC-USD",
        timeframe="5m",
        bars=trend_pullback_bars(),
        config=StrategyConfig(),
    )
    assert ctx.ema9 is not None and ctx.ema20 is not None
    assert ctx.ema21 is not None and ctx.ema50 is not None
    assert ctx.rsi is not None and ctx.macd_hist is not None
    assert ctx.stoch_k is not None and ctx.adx is not None
    assert ctx.vwap is not None and ctx.volume_ratio is not None
    assert ctx.atr > 0
