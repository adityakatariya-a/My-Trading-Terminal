"""Tests for candle and quote validation.

The contract: bad rows are dropped and reported, never repaired. Gaps are
counted, never filled. Stale series are flagged, never relabelled as fresh.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.schemas import Candle
from app.services.validation import (
    ValidationError,
    validate_candle_series,
    validate_quote,
)

TF = 60


def candle(open_time: datetime, price: float = 100.0, **overrides) -> Candle:
    values = dict(
        open_time=open_time,
        open=price,
        high=price + 1,
        low=price - 1,
        close=price + 0.5,
        volume=10.0,
        is_final=True,
    )
    values.update(overrides)
    return Candle(**values)


def series(now: datetime, count: int = 5, tf: int = TF) -> list[Candle]:
    start = now - timedelta(seconds=tf * count)
    return [candle(start + timedelta(seconds=tf * i)) for i in range(count)]


def test_valid_series_passes_and_is_ordered():
    now = datetime.now(timezone.utc)
    result = validate_candle_series(series(now), TF, now=now)
    assert result.ok
    assert len(result.candles) == 5
    assert result.rejected == 0
    assert result.gaps == 0
    assert result.duplicates == 0
    assert result.out_of_order == 0


def test_duplicate_keeps_latest_observation():
    now = datetime.now(timezone.utc)
    bars = series(now, 3)
    duplicate = candle(bars[1].open_time, price=100.0, close=100.7)
    result = validate_candle_series(bars + [duplicate], TF, now=now)
    assert result.duplicates == 1
    assert len(result.candles) == 3
    kept = next(c for c in result.candles if c.open_time == bars[1].open_time)
    assert kept.close == 100.7


def test_out_of_order_candle_is_rejected_not_reordered():
    now = datetime.now(timezone.utc)
    bars = series(now, 3)
    late = candle(bars[0].open_time - timedelta(seconds=TF))
    result = validate_candle_series(bars + [late], TF, now=now)
    assert result.out_of_order == 1
    assert result.rejected == 1
    assert late.open_time not in {c.open_time for c in result.candles}


def test_gap_is_counted_and_never_filled():
    now = datetime.now(timezone.utc)
    bars = series(now, 5)
    holed = [bars[0], bars[1], bars[3], bars[4]]
    result = validate_candle_series(holed, TF, now=now)
    assert result.gaps == 1
    assert len(result.candles) == 4
    assert any("missing_candles" in w for w in result.warnings)


def test_stale_series_is_flagged():
    now = datetime.now(timezone.utc)
    old = series(now - timedelta(hours=2), 5)
    result = validate_candle_series(old, TF, now=now)
    assert result.is_stale
    assert not result.ok
    assert any("stale_data" in w for w in result.warnings)


def test_future_candle_is_rejected():
    now = datetime.now(timezone.utc)
    bars = series(now, 3)
    future = candle(now + timedelta(seconds=TF * 5))
    result = validate_candle_series(bars + [future], TF, now=now)
    assert result.rejected == 1
    assert future.open_time not in {c.open_time for c in result.candles}


def test_impossible_ohlc_is_rejected():
    now = datetime.now(timezone.utc)
    bars = series(now, 3)
    bad = Candle.model_construct(
        open_time=now - timedelta(seconds=TF),
        open=100.0,
        high=90.0,
        low=110.0,
        close=100.0,
        volume=1.0,
        is_final=True,
    )
    result = validate_candle_series(bars + [bad], TF, now=now)
    assert result.rejected == 1


def test_non_finite_price_is_rejected():
    now = datetime.now(timezone.utc)
    bars = series(now, 3)
    bad = Candle.model_construct(
        open_time=now - timedelta(seconds=TF),
        open=float("nan"),
        high=101.0,
        low=99.0,
        close=100.0,
        volume=1.0,
        is_final=True,
    )
    result = validate_candle_series(bars + [bad], TF, now=now)
    assert result.rejected == 1


def test_no_valid_candles_raises():
    now = datetime.now(timezone.utc)
    bad = Candle.model_construct(
        open_time=now,
        open=float("inf"),
        high=float("inf"),
        low=float("inf"),
        close=float("inf"),
        volume=1.0,
        is_final=True,
    )
    with pytest.raises(ValidationError) as info:
        validate_candle_series([bad], TF, now=now)
    assert info.value.code == "NO_VALID_CANDLES"


def test_bad_timeframe_raises():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError) as info:
        validate_candle_series(series(now), 0, now=now)
    assert info.value.code == "BAD_TIMEFRAME"


def test_quote_spread_and_freshness():
    now = datetime.now(timezone.utc)
    quote = validate_quote(bid=100.0, ask=100.1, last=100.05, fetched_at=now, now=now)
    assert quote.spread == pytest.approx(0.1)
    assert quote.spread_bps == pytest.approx(0.1 / 100.05 * 10_000, rel=1e-3)
    assert not quote.is_stale


def test_quote_crossed_market_rejected():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError) as info:
        validate_quote(bid=101.0, ask=100.0, last=100.5, fetched_at=now, now=now)
    assert info.value.code == "CROSSED_MARKET"


def test_quote_non_positive_rejected():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError) as info:
        validate_quote(bid=0.0, ask=100.0, last=50.0, fetched_at=now, now=now)
    assert info.value.code == "NON_POSITIVE_PRICE"


def test_quote_future_timestamp_rejected():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError) as info:
        validate_quote(
            bid=100.0,
            ask=100.1,
            last=100.0,
            fetched_at=now + timedelta(seconds=30),
            now=now,
        )
    assert info.value.code == "FUTURE_TIMESTAMP"


def test_quote_stale_flag():
    now = datetime.now(timezone.utc)
    quote = validate_quote(
        bid=100.0,
        ask=100.1,
        last=100.0,
        fetched_at=now - timedelta(seconds=120),
        now=now,
        max_age_seconds=60,
    )
    assert quote.is_stale
