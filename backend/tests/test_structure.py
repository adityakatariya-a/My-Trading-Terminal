"""Market-structure detection, including the no-look-ahead guarantee."""

from __future__ import annotations

import pytest

from app.analysis import structure as st
from app.analysis.indicators import Bar


def bar(o: float, h: float, l: float, c: float, v: float = 100.0) -> Bar:
    return Bar(open=o, high=h, low=l, close=c, volume=v)


def zigzag() -> list[Bar]:
    """A clean up-trend: higher highs and higher lows.

    Pivots are explicit so ``left=1, right=1`` detection is deterministic:
    swing highs at indices 1/3/5 and swing lows at 2/4/6.
    """
    rows = [
        (99.5, 100.0, 99.0, 99.8),
        (99.8, 102.0, 100.5, 101.5),
        (100.8, 101.0, 99.0, 99.5),
        (99.5, 103.5, 100.0, 103.0),
        (102.0, 102.5, 99.8, 100.2),
        (100.2, 105.0, 100.5, 104.6),
        (103.5, 104.0, 100.2, 100.8),
        (100.8, 106.0, 101.0, 105.5),
    ]
    return [bar(*row) for row in rows]


def mirror(bars: list[Bar], axis: float = 105.0) -> list[Bar]:
    """Reflect bars around a price axis, turning an up-trend into a down-trend."""
    return [
        bar(
            2 * axis - item.open,
            2 * axis - item.low,
            2 * axis - item.high,
            2 * axis - item.close,
            item.volume,
        )
        for item in bars
    ]


def test_swing_detection_requires_confirmation_bars():
    bars = zigzag()
    swings = st.find_swings(bars, left=1, right=2)
    for point in swings:
        assert point.index + 2 <= len(bars) - 1
    # A pivot on the final bar cannot exist because no confirmation bars follow.
    assert all(point.index < len(bars) - 2 for point in swings)


def test_swings_are_prefix_invariant():
    bars = zigzag()
    full = st.find_swings(bars, left=1, right=2)
    cut = 5
    prefix = st.find_swings(bars[: cut + 1], left=1, right=2)
    expected = [point for point in full if point.index + 2 <= cut]
    assert prefix == expected


def test_structure_sequence_and_bias():
    bars = zigzag()
    swings = st.find_swings(bars, left=1, right=1)
    sequence = st.structure_sequence(swings)
    labels = {item["label"] for item in sequence}
    assert "HH" in labels and "HL" in labels
    assert st.structure_bias(swings) == "bullish"


def test_bearish_structure_bias():
    swings = st.find_swings(mirror(zigzag()), left=1, right=1)
    assert st.structure_bias(swings) == "bearish"


def test_support_resistance_sides():
    bars = zigzag()
    swings = st.find_swings(bars, left=1, right=1)
    price = 103.0
    levels = st.support_resistance(swings, price, tolerance=0.3)
    for level in levels:
        if level["kind"] == "support":
            assert level["price"] < price
        else:
            assert level["price"] > price


def test_detect_bos_bullish():
    bars = zigzag() + [bar(104.8, 106.5, 104.7, 106.2)]
    swings = st.find_swings(bars[:-1], left=1, right=1)
    event = st.detect_bos(bars, swings)
    assert event is not None and event.bias == "bullish" and event.kind == "bos"


def test_detect_choch_after_flip():
    # Downtrend structure, then a close above the last swing high.
    bars = mirror(zigzag())
    swings = st.find_swings(bars, left=1, right=1)
    assert st.structure_bias(swings) == "bearish"
    last_high = st.latest_swing(swings, "high")
    assert last_high is not None
    bars.append(bar(bars[-1].close, last_high.price + 2.0, bars[-1].close - 0.1, last_high.price + 1.5))
    event = st.detect_choch(bars, swings)
    assert event is not None and event.kind == "choch" and event.bias == "bullish"


def test_consolidation_and_breakout():
    bars = [bar(100, 100.4, 99.6, 100.0) for _ in range(25)]
    atr_value = 0.5
    consolidation = st.detect_consolidation(bars, atr_value)
    assert consolidation is not None and consolidation["tight"]
    breakout_bars = bars + [bar(100.0, 101.2, 99.9, 101.0)]
    event = st.detect_breakout(breakout_bars, consolidation)
    assert event is not None and event.bias == "bullish"


def test_retest_holds_level():
    level = 101.0
    bars = [
        bar(101.0, 101.4, 100.9, 101.2),
        bar(101.2, 101.3, 100.8, 101.1),  # dips to the level
        bar(101.1, 101.5, 101.0, 101.3),
    ]
    assert st.detect_retest(bars, level, "bullish", tolerance=0.3)


def test_retest_fails_when_level_lost():
    level = 101.0
    bars = [bar(101.0, 101.1, 99.5, 99.6)]
    assert not st.detect_retest(bars, level, "bullish", tolerance=0.2)


def test_liquidity_sweep_bullish():
    rows = [
        (101, 101.4, 100.6, 101.0),
        (101.0, 101.2, 100.0, 100.2),  # swing low around 100
        (100.2, 100.8, 100.1, 100.6),
        (100.6, 100.9, 100.2, 100.7),
        (100.7, 101.0, 100.3, 100.8),
        (100.8, 101.0, 99.5, 100.9),  # wick below the swing low, closes back above
    ]
    bars = [bar(*row) for row in rows]
    swings = st.find_swings(bars, left=1, right=1)
    event = st.detect_liquidity_sweep(bars, swings, atr_value=0.6)
    assert event is not None and event.kind == "liquidity_sweep" and event.bias == "bullish"


def test_candlestick_patterns():
    bullish_engulf = [
        bar(101.0, 101.2, 99.8, 100.0),
        bar(99.9, 101.4, 99.8, 101.3),
    ]
    names = {item["name"] for item in st.candlestick_patterns(bullish_engulf)}
    assert "bullish_engulfing" in names

    hammer = [bar(100.0, 100.2, 98.9, 99.9), bar(99.9, 100.2, 97.0, 100.1)]
    assert "hammer" in {item["name"] for item in st.candlestick_patterns(hammer)}

    doji = [bar(100.0, 100.1, 99.9, 100.0), bar(100.0, 100.5, 99.5, 100.01)]
    assert "doji" in {item["name"] for item in st.candlestick_patterns(doji)}


def test_pattern_bias_aggregates():
    patterns = [{"name": "hammer", "bias": "bullish", "note": ""}]
    assert st.pattern_bias(patterns) == "bullish"
    assert st.pattern_bias([{"name": "doji", "bias": "neutral", "note": ""}]) == "neutral"


def test_swing_requires_positive_parameters():
    with pytest.raises(ValueError):
        st.find_swings([bar(1, 2, 0, 1)], left=0, right=1)
