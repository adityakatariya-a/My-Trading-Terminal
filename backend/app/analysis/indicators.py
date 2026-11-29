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


# --- Phase 5 indicators -----------------------------------------------------
#
# All of the functions below are strictly causal: the value at index ``i`` is a
# function of inputs ``0..i`` only. That is what guarantees the strategies that
# consume them cannot see future candles.


def _sma_with_gaps(
    values: Sequence[float | None], period: int
) -> list[float | None]:
    """SMA over a series that itself contains ``None`` warm-up gaps.

    The average is taken over the last ``period`` *defined* values, and the
    result is placed at the position of the current value. ``None`` is returned
    until ``period`` defined values are available.
    """
    if period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = [None] * len(values)
    window: list[float] = []
    for index, value in enumerate(values):
        if value is None:
            continue
        window.append(float(value))
        if len(window) > period:
            window.pop(0)
        if len(window) == period:
            out[index] = sum(window) / period
    return out


def ema_series(values: Sequence[float], period: int) -> list[float | None]:
    """Alias of :func:`ema`, kept for symmetry with the Phase 5 indicator set."""
    return ema(values, period)


def stochastic_rsi(
    values: Sequence[float],
    period: int = 14,
    k: int = 3,
    d: int = 3,
) -> tuple[list[float | None], list[float | None]]:
    """Stochastic RSI (%K smoothed, %D = SMA of %K).

    %K measures where RSI sits inside its own ``period``-bar range. It is
    bounded 0..100 and returns ``None`` during warm-up. A flat RSI range is
    treated as neutral (50) rather than dividing by zero.
    """
    if period <= 0 or k <= 0 or d <= 0:
        raise ValueError("periods must be positive")
    rsi_series = rsi(values, period)
    raw_k: list[float | None] = [None] * len(rsi_series)
    for index in range(len(rsi_series)):
        if rsi_series[index] is None:
            continue
        window = [
            value
            for value in rsi_series[index - period + 1 : index + 1]
            if value is not None
        ]
        if len(window) < period:
            continue
        low, high = min(window), max(window)
        if high == low:
            raw_k[index] = 50.0
        else:
            raw_k[index] = (rsi_series[index] - low) / (high - low) * 100
    k_line = _sma_with_gaps(raw_k, k)
    d_line = _sma_with_gaps(k_line, d)
    return k_line, d_line


def adx(
    bars: Sequence[Bar], period: int = 14
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Wilder's Average Directional Index with +DI and -DI.

    Returns ``(adx, plus_di, minus_di)`` aligned to the input. ADX > 25 is a
    trending market, < 20 is choppy — the strategies use it only as a filter,
    never as a standalone signal.
    """
    if period <= 0:
        raise ValueError("period must be positive")
    length = len(bars)
    adx_out: list[float | None] = [None] * length
    plus_di_out: list[float | None] = [None] * length
    minus_di_out: list[float | None] = [None] * length
    if length <= period:
        return adx_out, plus_di_out, minus_di_out

    ranges = true_range(bars)
    plus_dm = [0.0] * length
    minus_dm = [0.0] * length
    for index in range(1, length):
        up = bars[index].high - bars[index - 1].high
        down = bars[index - 1].low - bars[index].low
        plus_dm[index] = up if (up > down and up > 0) else 0.0
        minus_dm[index] = down if (down > up and down > 0) else 0.0

    smoothed_tr = sum(ranges[1 : period + 1])
    smoothed_plus = sum(plus_dm[1 : period + 1])
    smoothed_minus = sum(minus_dm[1 : period + 1])

    def _di(smoothed_up: float, smoothed_down: float) -> tuple[float, float]:
        if smoothed_tr <= 0:
            return 0.0, 0.0
        return (
            100 * smoothed_up / smoothed_tr,
            100 * smoothed_down / smoothed_tr,
        )

    plus, minus = _di(smoothed_plus, smoothed_minus)
    plus_di_out[period] = plus
    minus_di_out[period] = minus
    dx_values: list[float] = []
    total = plus + minus
    dx_values.append(100 * abs(plus - minus) / total if total > 0 else 0.0)

    for index in range(period + 1, length):
        smoothed_tr = smoothed_tr - smoothed_tr / period + ranges[index]
        smoothed_plus = smoothed_plus - smoothed_plus / period + plus_dm[index]
        smoothed_minus = smoothed_minus - smoothed_minus / period + minus_dm[index]
        plus, minus = _di(smoothed_plus, smoothed_minus)
        plus_di_out[index] = plus
        minus_di_out[index] = minus
        total = plus + minus
        dx_values.append(100 * abs(plus - minus) / total if total > 0 else 0.0)

    if len(dx_values) < period:
        return adx_out, plus_di_out, minus_di_out
    previous_adx = sum(dx_values[:period]) / period
    adx_index = period * 2
    if adx_index < length:
        adx_out[adx_index] = previous_adx
    for offset in range(period, len(dx_values)):
        previous_adx = (previous_adx * (period - 1) + dx_values[offset]) / period
        target = period + 1 + offset
        if target < length:
            adx_out[target] = previous_adx
    return adx_out, plus_di_out, minus_di_out


def volume_sma(volumes: Sequence[float], period: int = 20) -> list[float | None]:
    """Simple moving average of volume, used as the volume baseline."""
    return sma(volumes, period)


def vwap(bars: Sequence[Bar], period: int | None = None) -> list[float | None]:
    """Volume-weighted average price.

    ``period=None`` anchors VWAP at the first bar of the supplied series (pass
    one session's bars to get a session VWAP). A positive ``period`` yields a
    rolling VWAP. Warm-up entries are ``None`` when a rolling window is used.
    """
    if period is not None and period <= 0:
        raise ValueError("period must be positive")
    out: list[float | None] = []
    cumulative_pv = 0.0
    cumulative_volume = 0.0
    window: list[tuple[float, float]] = []
    for bar in bars:
        typical = (bar.high + bar.low + bar.close) / 3
        pv = typical * bar.volume
        if period is None:
            cumulative_pv += pv
            cumulative_volume += bar.volume
            out.append(cumulative_pv / cumulative_volume if cumulative_volume > 0 else None)
            continue
        window.append((pv, bar.volume))
        if len(window) > period:
            window.pop(0)
        if len(window) < period:
            out.append(None)
            continue
        total_pv = sum(item[0] for item in window)
        total_volume = sum(item[1] for item in window)
        out.append(total_pv / total_volume if total_volume > 0 else None)
    return out


def atr_percent(bars: Sequence[Bar], period: int = 14) -> list[float | None]:
    """ATR expressed as a percentage of the close — the volatility filter input."""
    atr_series = atr(bars, period)
    out: list[float | None] = []
    for value, bar in zip(atr_series, bars, strict=True):
        if value is None or bar.close <= 0:
            out.append(None)
        else:
            out.append(value / bar.close * 100)
    return out

