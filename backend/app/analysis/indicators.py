"""Pure, dependency-free technical indicators.

Every function returns a list aligned to the input length, using ``None`` for
warm-up values. No I/O, no global state — these are unit-testable primitives the
deterministic analysis engine composes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Bar:
    open: float
    high: float
    low: float
    close: float
    volume: float


def _clean(values: Sequence[float]) -> list[float]:
    out: list[float] = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("indicator input contains a non-finite value")
        out.append(number)
    return out


def sma(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    data = _clean(values)
    out: list[float | None] = [None] * len(data)
    running = 0.0
    for index, value in enumerate(data):
        running += value
        if index >= period:
            running -= data[index - period]
        if index >= period - 1:
            out[index] = running / period
    return out


def ema(values: Sequence[float], period: int) -> list[float | None]:
    if period <= 0:
        raise ValueError("period must be positive")
    data = _clean(values)
    out: list[float | None] = [None] * len(data)
    if len(data) < period:
        return out
    multiplier = 2 / (period + 1)
    seed = sum(data[:period]) / period
    out[period - 1] = seed
    previous = seed
    for index in range(period, len(data)):
        previous = (data[index] - previous) * multiplier + previous
        out[index] = previous
    return out


def rsi(values: Sequence[float], period: int = 14) -> list[float | None]:
    """Wilder's RSI."""
    data = _clean(values)
    out: list[float | None] = [None] * len(data)
    if len(data) <= period:
        return out

    gains = 0.0
    losses = 0.0
    for index in range(1, period + 1):
        delta = data[index] - data[index - 1]
        if delta >= 0:
            gains += delta
        else:
            losses -= delta
    avg_gain = gains / period
    avg_loss = losses / period
    out[period] = _rsi_value(avg_gain, avg_loss)

    for index in range(period + 1, len(data)):
        delta = data[index] - data[index - 1]
        gain = max(delta, 0.0)
        loss = max(-delta, 0.0)
        avg_gain = (avg_gain * (period - 1) + gain) / period
        avg_loss = (avg_loss * (period - 1) + loss) / period
        out[index] = _rsi_value(avg_gain, avg_loss)
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def true_range(bars: Sequence[Bar]) -> list[float]:
    out: list[float] = []
    for index, bar in enumerate(bars):
        if index == 0:
            out.append(bar.high - bar.low)
            continue
        previous_close = bars[index - 1].close
        out.append(
            max(
                bar.high - bar.low,
                abs(bar.high - previous_close),
                abs(bar.low - previous_close),
            )
        )
    return out


def atr(bars: Sequence[Bar], period: int = 14) -> list[float | None]:
    ranges = true_range(bars)
    out: list[float | None] = [None] * len(ranges)
    if len(ranges) < period:
        return out
    previous = sum(ranges[:period]) / period
    out[period - 1] = previous
    for index in range(period, len(ranges)):
        previous = (previous * (period - 1) + ranges[index]) / period
        out[index] = previous
    return out


def macd(
    values: Sequence[float],
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    fast_ema = ema(values, fast)
    slow_ema = ema(values, slow)
    line: list[float | None] = [
        (f - s) if f is not None and s is not None else None
        for f, s in zip(fast_ema, slow_ema, strict=True)
    ]
    defined = [value for value in line if value is not None]
    signal_values = ema(defined, signal)
    signal_line: list[float | None] = [None] * len(line)
    cursor = 0
    for index, value in enumerate(line):
        if value is None:
            continue
        signal_line[index] = signal_values[cursor]
        cursor += 1
    histogram: list[float | None] = [
        (line[i] - signal_line[i])
        if line[i] is not None and signal_line[i] is not None
        else None
        for i in range(len(line))
    ]
    return line, signal_line, histogram


def bollinger(
    values: Sequence[float], period: int = 20, mult: float = 2.0
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    data = _clean(values)
    mid = sma(data, period)
    upper: list[float | None] = [None] * len(data)
    lower: list[float | None] = [None] * len(data)
    for index in range(len(data)):
        if mid[index] is None:
            continue
        window = data[index - period + 1 : index + 1]
        mean = mid[index]
        assert mean is not None
        variance = sum((value - mean) ** 2 for value in window) / period
        deviation = math.sqrt(variance)
        upper[index] = mean + mult * deviation
        lower[index] = mean - mult * deviation
    return mid, upper, lower


def session_vwap(bars: Sequence[Bar]) -> list[float | None]:
    """VWAP that resets at each UTC day boundary."""
    out: list[float | None] = []
    cumulative_pv = 0.0
    cumulative_volume = 0.0
    for bar in bars:
        typical = (bar.high + bar.low + bar.close) / 3
        cumulative_pv += typical * bar.volume
        cumulative_volume += bar.volume
        out.append(cumulative_pv / cumulative_volume if cumulative_volume > 0 else None)
    return out


def relative_volume(volumes: Sequence[float], period: int = 20) -> float | None:
    data = _clean(volumes)
    if len(data) < period + 1:
        return None
    baseline = sum(data[-(period + 1) : -1]) / period
    if baseline <= 0:
        return None
    return data[-1] / baseline


def percentile_rank(series: Sequence[float], value: float) -> float:
    """Fraction of values at or below ``value``, as 0..100."""
    if not series:
        return 50.0
    below = sum(1 for item in series if item <= value)
    return (below / len(series)) * 100


def swing_high(bars: Sequence[Bar], lookback: int = 20) -> float | None:
    if len(bars) < 2:
        return None
    window = bars[-lookback:]
    return max(bar.high for bar in window)


def swing_low(bars: Sequence[Bar], lookback: int = 20) -> float | None:
    if len(bars) < 2:
        return None
    window = bars[-lookback:]
    return min(bar.low for bar in window)


def higher_highs_lows(bars: Sequence[Bar], window: int = 10) -> str:
    """Classify the recent swing sequence as bullish, bearish or neutral."""
    if len(bars) < window * 2:
        return "neutral"
    first = bars[-window * 2 : -window]
    second = bars[-window:]
    first_high, second_high = max(b.high for b in first), max(b.high for b in second)
    first_low, second_low = min(b.low for b in first), min(b.low for b in second)
    if second_high > first_high and second_low > first_low:
        return "bullish"
    if second_high < first_high and second_low < first_low:
        return "bearish"
    return "neutral"
