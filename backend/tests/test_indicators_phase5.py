"""Phase 5 indicators: EMA 20, Stochastic RSI, ADX/DMI, volume MA, VWAP, ATR%."""

from __future__ import annotations

import math

import pytest

from app.analysis import indicators as ind
from app.analysis.indicators import Bar


def bars_from_closes(closes: list[float], volume: float = 100.0) -> list[Bar]:
    out: list[Bar] = []
    previous = closes[0]
    for close in closes:
        out.append(
            Bar(
                open=previous,
                high=max(previous, close) + 0.2,
                low=min(previous, close) - 0.2,
                close=close,
                volume=volume,
            )
        )
        previous = close
    return out


def test_ema20_tracks_a_linear_series():
    closes = [float(value) for value in range(1, 61)]
    series = ind.ema_series(closes, 20)
    assert all(value is None for value in series[:19])
    assert series[19] is not None
    # EMA of a linear ramp lags the last value but stays below it.
    assert series[-1] is not None and series[-1] < closes[-1]
    assert series[-1] > series[19]


def test_stochastic_rsi_is_bounded_and_warms_up():
    closes = [100 + math.sin(i / 5) * 3 for i in range(120)]
    k_line, d_line = ind.stochastic_rsi(closes)
    defined_k = [value for value in k_line if value is not None]
    defined_d = [value for value in d_line if value is not None]
    assert defined_k and defined_d
    assert all(0.0 <= value <= 100.0 for value in defined_k)
    assert all(0.0 <= value <= 100.0 for value in defined_d)
    assert k_line[0] is None


def test_stochastic_rsi_flat_series_is_neutral():
    k_line, _ = ind.stochastic_rsi([100.0] * 60)
    defined = [value for value in k_line if value is not None]
    assert defined and all(value == pytest.approx(50.0) for value in defined)


def test_adx_high_on_trend_low_on_chop():
    trending = bars_from_closes([100 + i * 0.8 for i in range(120)])
    choppy = bars_from_closes([100 + math.sin(i / 2) * 0.5 for i in range(120)])
    trend_adx = [v for v in ind.adx(trending)[0] if v is not None][-1]
    chop_adx = [v for v in ind.adx(choppy)[0] if v is not None][-1]
    assert 0 <= trend_adx <= 100 and 0 <= chop_adx <= 100
    assert trend_adx > chop_adx
    plus_di = [v for v in ind.adx(trending)[1] if v is not None][-1]
    minus_di = [v for v in ind.adx(trending)[2] if v is not None][-1]
    assert plus_di > minus_di


def test_volume_sma_aligns_with_warmup():
    volumes = [float(value) for value in range(1, 31)]
    series = ind.volume_sma(volumes, 20)
    assert series[18] is None
    assert series[19] == pytest.approx(sum(volumes[:20]) / 20)
    assert series[-1] == pytest.approx(sum(volumes[-20:]) / 20)


def test_vwap_cumulative_and_rolling():
    bars = bars_from_closes([100.0, 101.0, 102.0, 103.0], volume=10.0)
    cumulative = ind.vwap(bars)
    rolling = ind.vwap(bars, period=2)
    assert cumulative[0] is not None
    assert rolling[0] is None and rolling[1] is not None
    typical_0 = (bars[0].high + bars[0].low + bars[0].close) / 3
    assert cumulative[0] == pytest.approx(typical_0)
    assert cumulative[-1] == pytest.approx(
        sum((b.high + b.low + b.close) / 3 * b.volume for b in bars) / 40.0
    )


def test_atr_percent_is_positive():
    bars = bars_from_closes([100 + math.sin(i / 3) * 2 for i in range(80)])
    series = ind.atr_percent(bars)
    defined = [value for value in series if value is not None]
    assert defined and all(value > 0 for value in defined)


def test_indicators_reject_non_finite_input():
    with pytest.raises(ValueError):
        ind.ema([1.0, float("nan"), 3.0], 2)
