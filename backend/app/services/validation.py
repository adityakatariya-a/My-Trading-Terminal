"""Market-data validation.

Every candle and quote is checked before it reaches a consumer. Bad rows are
*dropped and reported* — never repaired, never interpolated, never replaced with
synthetic values. Missing intervals are surfaced as gaps so callers can show
"data missing" instead of drawing a straight line through a hole.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.schemas import Candle


class ValidationError(ValueError):
    """Raised when an entire payload is unusable."""

    def __init__(self, code: str, detail: str) -> None:
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


@dataclass
class CandleValidation:
    candles: list[Candle]
    warnings: list[str] = field(default_factory=list)
    rejected: int = 0
    gaps: int = 0
    out_of_order: int = 0
    duplicates: int = 0
    is_stale: bool = False
    last_age_seconds: float | None = None

    @property
    def ok(self) -> bool:
        return bool(self.candles) and not self.is_stale


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _finite(*values: float) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(float(v)) for v in values)


def validate_candle_series(
    candles: list[Candle],
    timeframe_seconds: int,
    *,
    now: datetime | None = None,
    max_age_factor: int = 5,
    gap_factor: float = 1.5,
) -> CandleValidation:
    """Validate, de-duplicate and order a candle series without inventing data."""
    moment = now or datetime.now(timezone.utc)
    if timeframe_seconds <= 0:
        raise ValidationError("BAD_TIMEFRAME", "timeframe must be positive")

    warnings: list[str] = []
    rejected = 0
    seen: dict[datetime, Candle] = {}
    duplicates = 0
    out_of_order = 0
    previous: datetime | None = None

    for candle in candles:
        open_time = _aware(candle.open_time)
        if open_time > moment + timedelta(seconds=timeframe_seconds):
            rejected += 1
            continue
        if not _finite(candle.open, candle.high, candle.low, candle.close, candle.volume):
            rejected += 1
            continue
        if min(candle.open, candle.high, candle.low, candle.close) <= 0 or candle.volume < 0:
            rejected += 1
            continue
        if candle.high < candle.low:
            rejected += 1
            continue
        if candle.high < max(candle.open, candle.close) or candle.low > min(
            candle.open, candle.close
        ):
            rejected += 1
            continue

        if open_time in seen:
            duplicates += 1
            # Keep the newest observation of the same bar.
            seen[open_time] = candle
            continue
        if previous is not None and open_time < previous:
            out_of_order += 1
            rejected += 1
            continue
        previous = open_time
        seen[open_time] = candle

    ordered = [seen[key] for key in sorted(seen)]
    if not ordered:
        raise ValidationError("NO_VALID_CANDLES", "no candle survived validation")

    gaps = 0
    for earlier, later in zip(ordered, ordered[1:]):
        delta = (later.open_time - earlier.open_time).total_seconds()
        if delta > timeframe_seconds * gap_factor:
            gaps += 1

    if rejected:
        warnings.append(f"rejected_rows: {rejected} invalid or out-of-order candle(s)")
    if duplicates:
        warnings.append(f"duplicate_candles: {duplicates} duplicate timestamp(s)")
    if out_of_order:
        warnings.append(f"out_of_order: {out_of_order} candle(s) arrived late")
    if gaps:
        warnings.append(f"missing_candles: {gaps} gap(s) — no data was filled")

    last_age = (moment - _aware(ordered[-1].open_time)).total_seconds()
    is_stale = last_age > max(timeframe_seconds * max_age_factor, 300)
    if is_stale:
        warnings.append(
            f"stale_data: last candle is {last_age:.0f}s old "
            f"(limit {max(timeframe_seconds * max_age_factor, 300)}s)"
        )

    return CandleValidation(
        candles=ordered,
        warnings=warnings,
        rejected=rejected,
        gaps=gaps,
        out_of_order=out_of_order,
        duplicates=duplicates,
        is_stale=is_stale,
        last_age_seconds=last_age,
    )


@dataclass
class QuoteValidation:
    bid: float
    ask: float
    last: float
    spread: float
    spread_bps: float
    is_stale: bool
    age_seconds: float


def validate_quote(
    *,
    bid: float,
    ask: float,
    last: float,
    fetched_at: datetime,
    now: datetime | None = None,
    max_age_seconds: float = 60.0,
) -> QuoteValidation:
    moment = now or datetime.now(timezone.utc)
    if not _finite(bid, ask, last):
        raise ValidationError("NON_FINITE_PRICE", "quote contains a non-finite price")
    if bid <= 0 or ask <= 0 or last <= 0:
        raise ValidationError("NON_POSITIVE_PRICE", "quote contains a non-positive price")
    if ask < bid:
        raise ValidationError("CROSSED_MARKET", "ask is below bid")
    mid = (bid + ask) / 2
    if mid <= 0:
        raise ValidationError("IMPOSSIBLE_PRICE", "mid price is not positive")
    age = (moment - _aware(fetched_at)).total_seconds()
    if age < -5:
        raise ValidationError("FUTURE_TIMESTAMP", "quote timestamp is in the future")
    spread = ask - bid
    return QuoteValidation(
        bid=bid,
        ask=ask,
        last=last,
        spread=round(spread, 10),
        spread_bps=round(spread / mid * 10_000, 4),
        is_stale=age > max_age_seconds,
        age_seconds=max(0.0, age),
    )
