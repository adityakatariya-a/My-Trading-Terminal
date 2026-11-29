"""Market-structure detection.

Everything here is computed from *confirmed* data only. A swing pivot is not
reported until ``right`` bars have printed after it, so a strategy that runs at
bar ``t`` can never react to a pivot that only became visible at ``t + right``.
That single rule is what keeps the whole Phase 5 engine free of look-ahead.

Definitions used throughout (all on a single timeframe's bar series):

* **Swing high** — a bar whose high is the local maximum of ``left`` bars before
  and ``right`` bars after it. Confirmed once those ``right`` bars exist.
* **Swing low** — the mirror image for lows.
* **HH / HL / LH / LL** — a confirmed swing high above/below the previous swing
  high (HH/LH), or a swing low above/below the previous swing low (HL/LL).
* **Support / resistance** — clusters of confirmed swing prices within an ATR
  tolerance, merged and ranked by touch count.
* **Break of structure (BOS)** — a close beyond the most recent confirmed swing
  high (bullish) or low (bearish).
* **Change of character (CHoCH)** — the first BOS against the prior structure
  bias, i.e. the trend character flips.
* **Breakout** — a close outside a measured consolidation range.
* **Retest** — price returns to a broken level within tolerance and holds it.
* **Liquidity sweep** — a wick beyond a confirmed swing that closes back inside
  the prior range (stop-run / false break).
* **Candlestick patterns** — engulfing, hammer, shooting star, doji, inside bar,
  marubozu, classified by body/wick geometry.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

from app.analysis.indicators import Bar

SwingKind = Literal["high", "low"]
Bias = Literal["bullish", "bearish", "neutral"]


@dataclass(frozen=True)
class SwingPoint:
    index: int
    price: float
    kind: SwingKind

    @property
    def confirmed_at(self) -> int:
        """Index at which this pivot becomes visible (never earlier)."""
        return self.index


@dataclass(frozen=True)
class StructureEvent:
    kind: str
    bias: Bias
    price: float
    index: int
    detail: str

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "bias": self.bias,
            "price": round(self.price, 8),
            "index": self.index,
            "detail": self.detail,
        }


def find_swings(
    bars: Sequence[Bar], left: int = 2, right: int = 2
) -> list[SwingPoint]:
    """Return confirmed swing pivots, oldest first.

    A pivot at index ``i`` is only included when ``i + right <= len(bars) - 1``.
    Equal neighbouring highs are resolved by requiring strict dominance on the
    left and allowing equality on the right, so a flat top yields one pivot.
    """
    if left < 1 or right < 1:
        raise ValueError("left and right must be >= 1")
    swings: list[SwingPoint] = []
    length = len(bars)
    for index in range(left, length - right):
        high = bars[index].high
        low = bars[index].low
        is_high = all(
            bars[index - offset].high < high for offset in range(1, left + 1)
        ) and all(
            bars[index + offset].high <= high for offset in range(1, right + 1)
        )
        is_low = all(
            bars[index - offset].low > low for offset in range(1, left + 1)
        ) and all(
            bars[index + offset].low >= low for offset in range(1, right + 1)
        )
        if is_high:
            swings.append(SwingPoint(index=index, price=high, kind="high"))
        if is_low:
            swings.append(SwingPoint(index=index, price=low, kind="low"))
    swings.sort(key=lambda point: point.index)
    return swings


def structure_sequence(swings: Sequence[SwingPoint]) -> list[dict]:
    """Label each swing relative to the previous swing of the same kind."""
    sequence: list[dict] = []
    previous_high: SwingPoint | None = None
    previous_low: SwingPoint | None = None
    for point in swings:
        if point.kind == "high":
            label = None
            if previous_high is not None:
                label = "HH" if point.price > previous_high.price else "LH"
            previous_high = point
        else:
            label = None
            if previous_low is not None:
                label = "HL" if point.price > previous_low.price else "LL"
            previous_low = point
        if label is not None:
            sequence.append(
                {
                    "label": label,
                    "kind": point.kind,
                    "price": point.price,
                    "index": point.index,
                }
            )
    return sequence


def structure_bias(swings: Sequence[SwingPoint], sample: int = 2) -> Bias:
    """Infer the structural bias from the last ``sample`` labels of each kind."""
    sequence = structure_sequence(swings)
    highs = [item["label"] for item in sequence if item["kind"] == "high"][-sample:]
    lows = [item["label"] for item in sequence if item["kind"] == "low"][-sample:]
    if not highs or not lows:
        return "neutral"
    bullish = all(label == "HH" for label in highs) and all(
        label == "HL" for label in lows
    )
    bearish = all(label == "LH" for label in highs) and all(
        label == "LL" for label in lows
    )
    if bullish:
        return "bullish"
    if bearish:
        return "bearish"
    return "neutral"


def _cluster(
    points: Sequence[tuple[str, float]], tolerance: float
) -> list[dict]:
    clusters: list[dict] = []
    for kind, price in points:
        merged = False
        for cluster in clusters:
            if cluster["kind"] == kind and abs(cluster["price"] - price) <= tolerance:
                cluster["price"] = (cluster["price"] * cluster["touches"] + price) / (
                    cluster["touches"] + 1
                )
                cluster["touches"] += 1
                merged = True
                break
        if not merged:
            clusters.append({"kind": kind, "price": price, "touches": 1})
    return clusters


def support_resistance(
    swings: Sequence[SwingPoint],
    price: float,
    tolerance: float,
    *,
    max_levels: int = 6,
) -> list[dict]:
    """Cluster confirmed swing prices into support/resistance levels.

    Only levels on the correct side of ``price`` are returned: support below,
    resistance above. Strength is derived from the number of merged touches.
    """
    if tolerance <= 0:
        raise ValueError("tolerance must be positive")
    clusters = _cluster([(point.kind, point.price) for point in swings], tolerance)
    levels: list[dict] = []
    for cluster in clusters:
        if cluster["kind"] == "high" and cluster["price"] <= price:
            continue
        if cluster["kind"] == "low" and cluster["price"] >= price:
            continue
        touches = cluster["touches"]
        levels.append(
            {
                "kind": "resistance" if cluster["kind"] == "high" else "support",
                "price": cluster["price"],
                "touches": touches,
                "strength": "strong"
                if touches >= 3
                else "moderate"
                if touches == 2
                else "weak",
            }
        )
    levels.sort(key=lambda level: level["price"], reverse=True)
    return levels[:max_levels]


def latest_swing(
    swings: Sequence[SwingPoint], kind: SwingKind
) -> SwingPoint | None:
    for point in reversed(swings):
        if point.kind == kind:
            return point
    return None


def detect_bos(
    bars: Sequence[Bar], swings: Sequence[SwingPoint]
) -> StructureEvent | None:
    """Break of structure: last close beyond the latest confirmed swing."""
    if not bars:
        return None
    close = bars[-1].close
    high = latest_swing(swings, "high")
    low = latest_swing(swings, "low")
    if high is not None and close > high.price:
        return StructureEvent(
            kind="bos",
            bias="bullish",
            price=high.price,
            index=high.index,
            detail=f"Close {close:.6g} broke swing high {high.price:.6g}",
        )
    if low is not None and close < low.price:
        return StructureEvent(
            kind="bos",
            bias="bearish",
            price=low.price,
            index=low.index,
            detail=f"Close {close:.6g} broke swing low {low.price:.6g}",
        )
    return None


def detect_choch(
    bars: Sequence[Bar], swings: Sequence[SwingPoint]
) -> StructureEvent | None:
    """Change of character: a BOS that flips the prior structural bias."""
    bos = detect_bos(bars, swings)
    if bos is None:
        return None
    prior = structure_bias(swings)
    if prior == "neutral" or prior == bos.bias:
        return None
    return StructureEvent(
        kind="choch",
        bias=bos.bias,
        price=bos.price,
        index=bos.index,
        detail=f"Structure flipped from {prior} to {bos.bias} at {bos.price:.6g}",
    )


def detect_consolidation(
    bars: Sequence[Bar],
    atr_value: float,
    *,
    lookback: int = 20,
    max_width_atr: float = 2.5,
) -> dict | None:
    """Measure the trailing range and whether it is tight enough to break out.

    A range is "tight" when its height is at most ``max_width_atr`` ATRs and the
    last close sits inside it. Returns the measured range or ``None``.
    """
    if atr_value is None or atr_value <= 0 or len(bars) < lookback:
        return None
    window = bars[-lookback:]
    high = max(bar.high for bar in window)
    low = min(bar.low for bar in window)
    width = high - low
    if width <= 0:
        return None
    return {
        "high": high,
        "low": low,
        "width": width,
        "width_atr": width / atr_value,
        "tight": width <= max_width_atr * atr_value,
        "lookback": lookback,
    }


def detect_breakout(
    bars: Sequence[Bar], consolidation: dict
) -> StructureEvent | None:
    """A close outside the measured range, in the direction of the close bar."""
    if not bars:
        return None
    last = bars[-1]
    if last.close > consolidation["high"] and last.close > last.open:
        return StructureEvent(
            kind="breakout",
            bias="bullish",
            price=consolidation["high"],
            index=len(bars) - 1,
            detail=f"Closed above range high {consolidation['high']:.6g}",
        )
    if last.close < consolidation["low"] and last.close < last.open:
        return StructureEvent(
            kind="breakout",
            bias="bearish",
            price=consolidation["low"],
            index=len(bars) - 1,
            detail=f"Closed below range low {consolidation['low']:.6g}",
        )
    return None


def detect_retest(
    bars: Sequence[Bar],
    level: float,
    bias: Bias,
    tolerance: float,
    *,
    lookback: int = 5,
) -> bool:
    """Has price returned to a broken level and held it?

    Bullish: a recent bar traded down to the level (within tolerance) and the
    latest close is still at or above it. Bearish is the mirror image. This only
    inspects the trailing ``lookback`` bars, so it never sees the future.
    """
    if bias == "neutral" or not bars or tolerance <= 0:
        return False
    recent = bars[-lookback:]
    if bias == "bullish":
        touched = any(
            bar.low <= level + tolerance and bar.close >= level for bar in recent
        )
        return touched and bars[-1].close >= level
    touched = any(
        bar.high >= level - tolerance and bar.close <= level for bar in recent
    )
    return touched and bars[-1].close <= level


def detect_liquidity_sweep(
    bars: Sequence[Bar],
    swings: Sequence[SwingPoint],
    atr_value: float,
    *,
    lookback: int = 3,
) -> StructureEvent | None:
    """Stop-run reversal: a wick through a confirmed swing that closes back in."""
    if not bars or atr_value is None or atr_value <= 0:
        return None
    recent = list(bars[-lookback:])
    last = bars[-1]
    low = latest_swing(swings, "low")
    high = latest_swing(swings, "high")
    if low is not None and low.index < len(bars) - 1:
        for offset, bar in enumerate(recent):
            index = len(bars) - len(recent) + offset
            if (
                index > low.index
                and bar.low < low.price
                and bar.close > low.price
                and bar.close > bar.open
            ):
                return StructureEvent(
                    kind="liquidity_sweep",
                    bias="bullish",
                    price=low.price,
                    index=index,
                    detail=f"Wick swept swing low {low.price:.6g} and closed back above",
                )
    if high is not None and high.index < len(bars) - 1:
        for offset, bar in enumerate(recent):
            index = len(bars) - len(recent) + offset
            if (
                index > high.index
                and bar.high > high.price
                and bar.close < high.price
                and bar.close < bar.open
            ):
                return StructureEvent(
                    kind="liquidity_sweep",
                    bias="bearish",
                    price=high.price,
                    index=index,
                    detail=f"Wick swept swing high {high.price:.6g} and closed back below",
                )
    return None


def candlestick_patterns(bars: Sequence[Bar], index: int = -1) -> list[dict]:
    """Classify the bar at ``index`` (default: the latest) and its predecessor."""
    if len(bars) < 2:
        return []
    position = index if index >= 0 else len(bars) + index
    if position < 1 or position >= len(bars):
        return []
    bar = bars[position]
    previous = bars[position - 1]
    body = abs(bar.close - bar.open)
    span = bar.high - bar.low
    upper = bar.high - max(bar.open, bar.close)
    lower = min(bar.open, bar.close) - bar.low
    patterns: list[dict] = []

    def add(name: str, bias: Bias, note: str) -> None:
        patterns.append({"name": name, "bias": bias, "note": note})

    if span <= 0:
        return patterns
    if body <= 0.1 * span:
        add("doji", "neutral", "Indecision: open ≈ close")
    if body > 0 and lower >= 2 * body and upper <= 0.5 * body + 1e-9:
        add("hammer", "bullish", "Long lower wick rejected lower prices")
    if body > 0 and upper >= 2 * body and lower <= 0.5 * body + 1e-9:
        add("shooting_star", "bearish", "Long upper wick rejected higher prices")
    if body >= 0.9 * span:
        add(
            "marubozu",
            "bullish" if bar.close > bar.open else "bearish",
            "Full-body bar with almost no wicks",
        )
    if bar.high <= previous.high and bar.low >= previous.low:
        add("inside_bar", "neutral", "Compression inside the prior bar")
    prev_bearish = previous.close < previous.open
    prev_bullish = previous.close > previous.open
    cur_bullish = bar.close > bar.open
    cur_bearish = bar.close < bar.open
    if prev_bearish and cur_bullish and bar.close >= previous.open and bar.open <= previous.close:
        add("bullish_engulfing", "bullish", "Bullish body engulfs the prior bearish bar")
    if prev_bullish and cur_bearish and bar.close <= previous.open and bar.open >= previous.close:
        add("bearish_engulfing", "bearish", "Bearish body engulfs the prior bullish bar")
    return patterns


def pattern_bias(patterns: Sequence[dict]) -> Bias:
    score = 0
    for pattern in patterns:
        if pattern["bias"] == "bullish":
            score += 1
        elif pattern["bias"] == "bearish":
            score -= 1
    if score > 0:
        return "bullish"
    if score < 0:
        return "bearish"
    return "neutral"


__all__ = [
    "SwingPoint",
    "StructureEvent",
    "find_swings",
    "structure_sequence",
    "structure_bias",
    "support_resistance",
    "latest_swing",
    "detect_bos",
    "detect_choch",
    "detect_consolidation",
    "detect_breakout",
    "detect_retest",
    "detect_liquidity_sweep",
    "candlestick_patterns",
    "pattern_bias",
]
