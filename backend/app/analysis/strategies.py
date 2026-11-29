"""Deterministic scalping strategies (Phase 5).

Three strategies run over a single timeframe's verified bars:

* **A — EMA + VWAP trend following**: trade with the intraday trend, only on a
  pullback to the EMAs, with price on the correct side of VWAP and momentum and
  volume confirming.
* **B — Breakout and retest**: measure a consolidation, require a confirmed
  breakout *and* a retest that holds before a signal is emitted.
* **C — Support/resistance reversal**: trade a rejection at a relevant level with
  reversal momentum and a stop placed beyond the level.

Rules that are never bent:
  * No trade without a stop on the correct side of entry.
  * No signal from unconfirmed structure (see :mod:`app.analysis.structure`).
  * When conditions fail the result is ``no_trade`` with explicit reasons — the
    engine never forces a setup.
  * The score is a screening score, not a win probability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from app.analysis import indicators as ind
from app.analysis import structure as st
from app.analysis.indicators import Bar
from app.analysis.setup_scoring import SetupScoreInputs, score_setup

STRATEGY_A = "ema_vwap_trend"
STRATEGY_B = "breakout_retest"
STRATEGY_C = "support_resistance_reversal"

STRATEGY_LABELS: dict[str, str] = {
    STRATEGY_A: "EMA + VWAP trend following",
    STRATEGY_B: "Breakout and retest",
    STRATEGY_C: "Support/resistance reversal",
}

EXPIRY_MINUTES: dict[str, int] = {
    "1m": 10,
    "3m": 15,
    "5m": 20,
    "15m": 40,
    "1h": 90,
    "1d": 1440,
}


@dataclass(frozen=True)
class StrategyConfig:
    """Hard filters applied before any strategy is evaluated."""

    spread_bps: float = 1.0
    max_spread_bps: float = 5.0
    min_atr_pct: float = 0.05
    max_atr_pct: float = 3.0
    min_dollar_volume: float = 0.0
    min_bars: int = 60
    min_score: int = 65
    min_rr: float = 1.2
    swing_left: int = 2
    swing_right: int = 2


@dataclass(frozen=True)
class MarketContext:
    instrument: str
    timeframe: str
    bars: list[Bar]
    price: float
    atr: float
    atr_pct: float
    ema9: float | None
    ema20: float | None
    ema21: float | None
    ema50: float | None
    rsi: float | None
    rsi_prev: float | None
    macd_hist: float | None
    macd_hist_prev: float | None
    stoch_k: float | None
    adx: float | None
    plus_di: float | None
    minus_di: float | None
    vwap: float | None
    volume_ratio: float | None
    dollar_volume: float
    swings: list[st.SwingPoint]
    structure: str
    levels: list[dict]
    patterns: list[dict]
    bos: st.StructureEvent | None
    choch: st.StructureEvent | None
    spread_bps: float
    data_status: str

    @property
    def trend(self) -> str:
        if self.ema9 is None or self.ema21 is None or self.ema50 is None:
            return "neutral"
        if self.ema9 > self.ema21 > self.ema50:
            return "long"
        if self.ema9 < self.ema21 < self.ema50:
            return "short"
        return "neutral"


@dataclass
class StrategyResult:
    instrument: str
    strategy: str
    strategy_label: str
    timeframe: str
    status: str  # "signal" | "no_trade"
    direction: str | None = None
    entry: float | None = None
    entry_zone: tuple[float, float] | None = None
    stop: float | None = None
    invalidation: float | None = None
    take_profits: list[dict] = field(default_factory=list)
    rr: float | None = None
    score: int = 0
    score_components: list[dict] = field(default_factory=list)
    supporting: list[str] = field(default_factory=list)
    opposing: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    expiry_conditions: list[str] = field(default_factory=list)
    reasons: list[dict] = field(default_factory=list)
    data_status: str = "unavailable"

    @property
    def supporting_indicators(self) -> list[str]:
        return self.supporting

    @property
    def opposing_indicators(self) -> list[str]:
        return self.opposing

    @property
    def market_conditions(self) -> list[str]:
        return self.conditions

    def to_dict(self) -> dict:
        return {
            "instrument": self.instrument,
            "strategy": self.strategy,
            "strategy_label": self.strategy_label,
            "timeframe": self.timeframe,
            "status": self.status,
            "direction": self.direction,
            "entry": _round(self.entry),
            "entry_zone": list(self.entry_zone) if self.entry_zone else None,
            "stop": _round(self.stop),
            "invalidation": _round(self.invalidation),
            "take_profits": [
                {**tp, "price": _round(tp["price"])} for tp in self.take_profits
            ],
            "rr": self.rr,
            "score": self.score,
            "score_components": self.score_components,
            "supporting_indicators": self.supporting,
            "opposing_indicators": self.opposing,
            "market_conditions": self.conditions,
            "expiry_conditions": self.expiry_conditions,
            "reasons": self.reasons,
            "data_status": self.data_status,
        }


def _round(value: float | None) -> float | None:
    if value is None:
        return None
    if abs(value) >= 1000:
        return round(value, 2)
    if abs(value) >= 1:
        return round(value, 4)
    return round(value, 6)


def _last(values: Sequence[float | None]) -> float | None:
    for value in reversed(values):
        if value is not None:
            return value
    return None


def _prev(values: Sequence[float | None]) -> float | None:
    seen = 0
    for value in reversed(values):
        if value is None:
            continue
        seen += 1
        if seen == 2:
            return value
    return None


def build_context(
    *,
    instrument: str,
    timeframe: str,
    bars: Sequence[Bar],
    config: StrategyConfig,
    data_status: str = "live",
) -> MarketContext:
    bars = list(bars)
    closes = [bar.close for bar in bars]
    volumes = [bar.volume for bar in bars]
    price = closes[-1] if closes else 0.0
    atr_series = ind.atr(bars)
    atr_value = _last(atr_series) or 0.0
    atr_pct_series = ind.atr_percent(bars)
    atr_pct = _last(atr_pct_series) or 0.0
    macd_line, macd_signal, macd_hist = ind.macd(closes)
    stoch_k, _ = ind.stochastic_rsi(closes)
    adx_series, plus_di, minus_di = ind.adx(bars)
    swings = st.find_swings(bars, config.swing_left, config.swing_right)
    tolerance = max(atr_value * 0.25, price * 0.0005)
    levels = st.support_resistance(swings, price, tolerance)
    dollar_volume = sum(bar.close * bar.volume for bar in bars[-20:]) / max(
        1, len(bars[-20:])
    )
    return MarketContext(
        instrument=instrument,
        timeframe=timeframe,
        bars=bars,
        price=price,
        atr=atr_value,
        atr_pct=atr_pct,
        ema9=_last(ind.ema(closes, 9)),
        ema20=_last(ind.ema(closes, 20)),
        ema21=_last(ind.ema(closes, 21)),
        ema50=_last(ind.ema(closes, 50)),
        rsi=_last(ind.rsi(closes)),
        rsi_prev=_prev(ind.rsi(closes)),
        macd_hist=_last(macd_hist),
        macd_hist_prev=_prev(macd_hist),
        stoch_k=_last(stoch_k),
        adx=_last(adx_series),
        plus_di=_last(plus_di),
        minus_di=_last(minus_di),
        vwap=_last(ind.vwap(bars)),
        volume_ratio=ind.relative_volume(volumes),
        dollar_volume=dollar_volume,
        swings=swings,
        structure=st.structure_bias(swings),
        levels=levels,
        patterns=st.candlestick_patterns(bars),
        bos=st.detect_bos(bars, swings),
        choch=st.detect_choch(bars, swings),
        spread_bps=config.spread_bps,
        data_status=data_status,
    )


# -- shared helpers ---------------------------------------------------------


def _targets(direction: str, entry: float, stop: float) -> list[dict]:
    risk = abs(entry - stop)
    sign = 1 if direction == "long" else -1
    return [
        {"label": "TP1", "price": entry + sign * 1.5 * risk, "rr": 1.5, "size_pct": 50},
        {"label": "TP2", "price": entry + sign * 2.5 * risk, "rr": 2.5, "size_pct": 30},
        {"label": "TP3", "price": entry + sign * 4.0 * risk, "rr": 4.0, "size_pct": 20},
    ]


def _expiry(timeframe: str) -> list[str]:
    minutes = EXPIRY_MINUTES.get(timeframe, 30)
    return [
        f"Signal expires after {minutes} minutes if not triggered",
        "Invalidated on a close beyond the invalidation level",
        "Cancel if spread widens beyond the configured cap",
    ]


def _entry_zone(direction: str, entry: float, atr_value: float) -> tuple[float, float]:
    if direction == "long":
        return (entry - atr_value * 0.15, entry + atr_value * 0.05)
    return (entry - atr_value * 0.05, entry + atr_value * 0.15)


def _score(
    ctx: MarketContext,
    direction: str,
    *,
    confirmations: int,
    entry_confirmed: bool,
    rr: float,
    structure_override: str | None = None,
) -> tuple[int, list[dict]]:
    structure = structure_override or ctx.structure
    return score_setup(
        SetupScoreInputs(
            direction=direction,
            trend=ctx.trend,
            structure=structure,
            entry_confirmed=entry_confirmed,
            confirmations=confirmations,
            relative_volume=ctx.volume_ratio,
            rsi=ctx.rsi,
            macd_histogram=ctx.macd_hist,
            stoch_k=ctx.stoch_k,
            rr=rr,
        )
    )


def _base_result(ctx: MarketContext, strategy: str) -> StrategyResult:
    return StrategyResult(
        instrument=ctx.instrument,
        strategy=strategy,
        strategy_label=STRATEGY_LABELS[strategy],
        timeframe=ctx.timeframe,
        status="no_trade",
        data_status=ctx.data_status,
        expiry_conditions=_expiry(ctx.timeframe),
    )


def _signal(
    ctx: MarketContext,
    result: StrategyResult,
    *,
    direction: str,
    stop: float,
    confirmations: int,
    supporting: list[str],
    opposing: list[str],
    conditions: list[str],
    structure_override: str | None = None,
) -> StrategyResult:
    entry = ctx.price
    if direction == "long" and stop >= entry:
        result.reasons = [
            {"code": "INVALID_STOP", "detail": "Stop is not below entry for a long."}
        ]
        return result
    if direction == "short" and stop <= entry:
        result.reasons = [
            {"code": "INVALID_STOP", "detail": "Stop is not above entry for a short."}
        ]
        return result
    if stop <= 0 or entry <= 0:
        result.reasons = [
            {"code": "INVALID_PRICE", "detail": "Entry or stop is not positive."}
        ]
        return result

    targets = _targets(direction, entry, stop)
    rr = targets[1]["rr"]
    score, components = _score(
        ctx,
        direction,
        confirmations=confirmations,
        entry_confirmed=True,
        rr=rr,
        structure_override=structure_override,
    )
    result.status = "signal"
    result.direction = direction
    result.entry = entry
    result.entry_zone = _entry_zone(direction, entry, ctx.atr)
    result.stop = stop
    result.invalidation = stop
    result.take_profits = targets
    result.rr = rr
    result.score = score
    result.score_components = components
    result.supporting = supporting
    result.opposing = opposing
    result.conditions = conditions
    result.reasons = []
    return result


# -- Strategy A -------------------------------------------------------------


def strategy_a_ema_vwap(ctx: MarketContext, config: StrategyConfig) -> StrategyResult:
    """EMA + VWAP trend following with a pullback entry."""
    result = _base_result(ctx, STRATEGY_A)
    if ctx.atr <= 0 or ctx.ema9 is None or ctx.ema21 is None or ctx.ema50 is None:
        result.reasons = [
            {"code": "INSUFFICIENT_INDICATORS", "detail": "EMA/ATR warm-up incomplete."}
        ]
        return result

    direction = ctx.trend
    if direction == "neutral":
        result.reasons = [
            {"code": "NO_TREND", "detail": "EMA 9/21/50 are not stacked in one direction."}
        ]
        return result

    supporting: list[str] = []
    opposing: list[str] = []
    reasons: list[dict] = []

    separation = abs(ctx.ema9 - ctx.ema21)
    if separation < ctx.atr * 0.1:
        reasons.append(
            {"code": "EMA_FLAT", "detail": "EMA 9 and 21 are too close to call a trend."}
        )
    else:
        supporting.append(f"EMA 9/21 separation {separation / ctx.atr:.2f} ATR")

    if ctx.vwap is None:
        reasons.append({"code": "NO_VWAP", "detail": "VWAP is unavailable."})
    elif direction == "long" and ctx.price < ctx.vwap:
        reasons.append(
            {"code": "WRONG_SIDE_VWAP", "detail": "Price is below VWAP for a long."}
        )
    elif direction == "short" and ctx.price > ctx.vwap:
        reasons.append(
            {"code": "WRONG_SIDE_VWAP", "detail": "Price is above VWAP for a short."}
        )
    else:
        supporting.append("Price on the correct side of VWAP")

    if ctx.macd_hist is None:
        reasons.append({"code": "NO_MACD", "detail": "MACD is unavailable."})
    elif (ctx.macd_hist > 0) != (direction == "long"):
        reasons.append(
            {"code": "MOMENTUM_DIVERGENCE", "detail": "MACD histogram opposes the trend."}
        )
    else:
        supporting.append("MACD histogram aligned with trend")

    if ctx.volume_ratio is None or ctx.volume_ratio < 1.0:
        reasons.append(
            {"code": "WEAK_VOLUME", "detail": "Relative volume is below 1.0×."}
        )
    else:
        supporting.append(f"Relative volume {ctx.volume_ratio:.2f}×")

    distance = abs(ctx.price - ctx.ema21)
    pulled_back = distance <= ctx.atr * 1.0
    if not pulled_back and len(ctx.bars) >= 3:
        recent = ctx.bars[-3:]
        if direction == "long":
            pulled_back = any(bar.low <= ctx.ema21 for bar in recent)
        else:
            pulled_back = any(bar.high >= ctx.ema21 for bar in recent)
    if not pulled_back:
        reasons.append(
            {
                "code": "NO_PULLBACK",
                "detail": "Price has not pulled back to the EMA 21 zone.",
            }
        )
    else:
        supporting.append("Pullback into the EMA 21 zone")

    if reasons:
        result.reasons = reasons
        result.supporting = supporting
        result.opposing = opposing
        result.conditions = [
            f"Trend {direction}",
            "Pullback entry required",
        ]
        return result

    if direction == "long":
        structural_stop = st.latest_swing(ctx.swings, "low")
        stop = min(
            structural_stop.price if structural_stop else ctx.price,
            ctx.ema50 or ctx.price,
        ) - ctx.atr * 0.25
    else:
        structural_stop = st.latest_swing(ctx.swings, "high")
        stop = max(
            structural_stop.price if structural_stop else ctx.price,
            ctx.ema50 or ctx.price,
        ) + ctx.atr * 0.25

    confirmations = 3 + (1 if ctx.adx is not None and ctx.adx >= 20 else 0)
    conditions = [
        f"Intraday trend {direction} (EMA stack)",
        "Price on the correct side of VWAP",
        "Momentum confirmed by MACD",
        "Volume at or above its 20-bar average",
        "Entry on a pullback to EMA 21",
    ]
    return _signal(
        ctx,
        result,
        direction=direction,
        stop=stop,
        confirmations=confirmations,
        supporting=supporting,
        opposing=opposing,
        conditions=conditions,
    )


# -- Strategy B -------------------------------------------------------------


def strategy_b_breakout_retest(
    ctx: MarketContext, config: StrategyConfig
) -> StrategyResult:
    """Consolidation → confirmed breakout → retest that holds."""
    result = _base_result(ctx, STRATEGY_B)
    if ctx.atr <= 0:
        result.reasons = [
            {"code": "INSUFFICIENT_INDICATORS", "detail": "ATR warm-up incomplete."}
        ]
        return result

    # Locate a confirmed breakout inside the recent window (never the future).
    # The consolidation is measured on the bars *before* each candidate breakout
    # bar, so post-breakout price action cannot widen the measured range.
    breakout: st.StructureEvent | None = None
    consolidation: dict | None = None
    window = min(len(ctx.bars) - 20, 8)
    for offset in range(2, window + 1):
        breakout_index = len(ctx.bars) - offset
        pre = ctx.bars[:breakout_index]
        if len(pre) < 20:
            continue
        measured = st.detect_consolidation(pre[-20:], ctx.atr)
        if measured is None or not measured["tight"]:
            continue
        candidate = st.detect_breakout(ctx.bars[: breakout_index + 1], measured)
        if candidate is not None:
            breakout = candidate
            consolidation = measured
            break

    if breakout is None or consolidation is None:
        result.reasons = [
            {
                "code": "NO_BREAKOUT",
                "detail": "No confirmed breakout from a tight range in the recent window.",
            }
        ]
        return result

    direction = "long" if breakout.bias == "bullish" else "short"
    level = breakout.price
    tolerance = max(ctx.atr * 0.5, ctx.price * 0.001)
    if not st.detect_retest(ctx.bars, level, breakout.bias, tolerance):
        result.reasons = [
            {
                "code": "AWAITING_RETEST",
                "detail": f"Breakout at {_round(level)} is not yet retested and held.",
            }
        ]
        return result

    supporting = [f"Confirmed {breakout.bias} breakout at {_round(level)}", "Retest held"]
    opposing: list[str] = []
    reasons: list[dict] = []

    if ctx.volume_ratio is None or ctx.volume_ratio < 1.2:
        reasons.append(
            {"code": "WEAK_BREAKOUT_VOLUME", "detail": "Breakout lacks volume (needs ≥1.2×)."}
        )
    else:
        supporting.append(f"Breakout volume {ctx.volume_ratio:.2f}×")

    if ctx.macd_hist is None or (ctx.macd_hist > 0) != (direction == "long"):
        reasons.append(
            {"code": "MOMENTUM_DIVERGENCE", "detail": "Momentum opposes the breakout."}
        )
    else:
        supporting.append("Momentum aligned with breakout")

    if ctx.structure != ("bullish" if direction == "long" else "bearish"):
        opposing.append(f"Higher-level structure is {ctx.structure}")

    if reasons:
        result.reasons = reasons
        result.supporting = supporting
        result.opposing = opposing
        return result

    buffer = ctx.atr * 0.5
    stop = level - buffer if direction == "long" else level + buffer
    confirmations = 3 + (1 if ctx.volume_ratio and ctx.volume_ratio >= 1.5 else 0)
    conditions = [
        "Consolidation measured",
        f"Confirmed {breakout.bias} breakout",
        "Retest of the broken level held",
        "Momentum and volume confirm",
    ]
    return _signal(
        ctx,
        result,
        direction=direction,
        stop=stop,
        confirmations=confirmations,
        supporting=supporting,
        opposing=opposing,
        conditions=conditions,
    )


# -- Strategy C -------------------------------------------------------------


def strategy_c_sr_reversal(
    ctx: MarketContext, config: StrategyConfig
) -> StrategyResult:
    """Rejection at a relevant support/resistance level with reversal momentum."""
    result = _base_result(ctx, STRATEGY_C)
    if ctx.atr <= 0 or len(ctx.bars) < 3:
        result.reasons = [
            {"code": "INSUFFICIENT_INDICATORS", "detail": "ATR/bar warm-up incomplete."}
        ]
        return result
    if not ctx.levels:
        result.reasons = [
            {"code": "NO_LEVEL", "detail": "No confirmed level sits on the correct side."}
        ]
        return result

    last = ctx.bars[-1]
    patterns = st.pattern_bias(ctx.patterns)
    tolerance = max(ctx.atr * 0.35, ctx.price * 0.001)

    support = next(
        (level for level in ctx.levels if level["kind"] == "support" and level["touches"] >= 2),
        None,
    )
    resistance = next(
        (level for level in ctx.levels if level["kind"] == "resistance" and level["touches"] >= 2),
        None,
    )

    direction: str | None = None
    level_price: float | None = None
    supporting: list[str] = []
    opposing: list[str] = []
    reasons: list[dict] = []

    if support is not None:
        rejected = (
            last.low <= support["price"] + tolerance
            and last.close > support["price"]
            and last.close > last.open
        )
        if rejected and patterns != "bearish":
            direction = "long"
            level_price = support["price"]
            supporting.append(
                f"Rejection of support {_round(support['price'])} ({support['strength']})"
            )
    if direction is None and resistance is not None:
        rejected = (
            last.high >= resistance["price"] - tolerance
            and last.close < resistance["price"]
            and last.close < last.open
        )
        if rejected and patterns != "bullish":
            direction = "short"
            level_price = resistance["price"]
            supporting.append(
                f"Rejection of resistance {_round(resistance['price'])} ({resistance['strength']})"
            )

    if direction is None or level_price is None:
        result.reasons = [
            {
                "code": "NO_REJECTION",
                "detail": "No qualified rejection at a confirmed level on this bar.",
            }
        ]
        result.supporting = supporting
        return result

    if patterns != "neutral":
        supporting.append(f"Candlestick pattern: {patterns}")
    if ctx.rsi is not None and ctx.rsi_prev is not None:
        turning = (ctx.rsi > ctx.rsi_prev) if direction == "long" else (ctx.rsi < ctx.rsi_prev)
        if turning:
            supporting.append(f"RSI turning ({ctx.rsi_prev:.1f} → {ctx.rsi:.1f})")
        else:
            reasons.append(
                {"code": "MOMENTUM_NOT_TURNING", "detail": "RSI is not turning with the reversal."}
            )
    else:
        reasons.append({"code": "NO_RSI", "detail": "RSI is unavailable."})

    if ctx.macd_hist is not None and ctx.macd_hist_prev is not None:
        improving = (
            ctx.macd_hist > ctx.macd_hist_prev
            if direction == "long"
            else ctx.macd_hist < ctx.macd_hist_prev
        )
        if improving:
            supporting.append("MACD histogram improving")
    if ctx.choch is not None and ctx.choch.bias == ("bullish" if direction == "long" else "bearish"):
        supporting.append("Change of character confirms the reversal")

    if reasons:
        result.reasons = reasons
        result.supporting = supporting
        result.opposing = opposing
        return result

    stop = (
        level_price - ctx.atr * 0.5
        if direction == "long"
        else level_price + ctx.atr * 0.5
    )
    stop_distance = abs(ctx.price - stop)
    if stop_distance > ctx.atr * 2.0:
        result.reasons = [
            {
                "code": "STOP_TOO_WIDE",
                "detail": "Invalidation is further than 2 ATR from entry; not a scalp.",
            }
        ]
        result.supporting = supporting
        return result

    confirmations = 2 + (1 if patterns != "neutral" else 0) + (
        1 if ctx.choch is not None else 0
    )
    conditions = [
        f"Relevant {('support' if direction == 'long' else 'resistance')} level",
        "Rejection candle at the level",
        "Reversal momentum confirmed",
        "Stop placed beyond the level",
    ]
    return _signal(
        ctx,
        result,
        direction=direction,
        stop=stop,
        confirmations=confirmations,
        supporting=supporting,
        opposing=opposing,
        conditions=conditions,
        structure_override="bullish" if direction == "long" else "bearish",
    )


STRATEGIES = {
    STRATEGY_A: strategy_a_ema_vwap,
    STRATEGY_B: strategy_b_breakout_retest,
    STRATEGY_C: strategy_c_sr_reversal,
}


def preflight_filters(ctx: MarketContext, config: StrategyConfig) -> list[dict]:
    """Hard market filters. Any failure means no strategy may emit a signal."""
    reasons: list[dict] = []
    if len(ctx.bars) < config.min_bars:
        reasons.append(
            {
                "code": "INSUFFICIENT_DATA",
                "detail": f"{len(ctx.bars)} bars; {config.min_bars} required.",
            }
        )
    if ctx.spread_bps > config.max_spread_bps:
        reasons.append(
            {
                "code": "SPREAD_TOO_WIDE",
                "detail": f"spread {ctx.spread_bps:.2f} bps > {config.max_spread_bps:.2f} bps",
            }
        )
    if ctx.atr_pct < config.min_atr_pct:
        reasons.append(
            {
                "code": "VOLATILITY_TOO_LOW",
                "detail": f"ATR {ctx.atr_pct:.3f}% < {config.min_atr_pct:.3f}%",
            }
        )
    if ctx.atr_pct > config.max_atr_pct:
        reasons.append(
            {
                "code": "VOLATILITY_TOO_HIGH",
                "detail": f"ATR {ctx.atr_pct:.3f}% > {config.max_atr_pct:.3f}%",
            }
        )
    if ctx.dollar_volume < config.min_dollar_volume:
        reasons.append(
            {
                "code": "ILLIQUID",
                "detail": (
                    f"average dollar volume {ctx.dollar_volume:,.0f} < "
                    f"{config.min_dollar_volume:,.0f}"
                ),
            }
        )
    return reasons


def evaluate(
    *,
    instrument: str,
    timeframe: str,
    bars: Sequence[Bar],
    config: StrategyConfig,
    data_status: str = "live",
    strategies: Sequence[str] | None = None,
) -> list[StrategyResult]:
    """Run the requested strategies (default: all three) and return their results.

    Hard filters are applied first; if any fail every strategy returns
    ``no_trade`` carrying the same reasons, so nothing is silently suppressed.
    """
    ctx = build_context(
        instrument=instrument,
        timeframe=timeframe,
        bars=bars,
        config=config,
        data_status=data_status,
    )
    keys = list(strategies) if strategies else list(STRATEGIES)
    blocked = preflight_filters(ctx, config)
    results: list[StrategyResult] = []
    for key in keys:
        builder = STRATEGIES.get(key)
        if builder is None:
            continue
        if blocked:
            result = _base_result(ctx, key)
            result.reasons = blocked
            result.score = 0
            results.append(result)
            continue
        results.append(builder(ctx, config))
    return results


__all__ = [
    "STRATEGY_A",
    "STRATEGY_B",
    "STRATEGY_C",
    "STRATEGY_LABELS",
    "STRATEGIES",
    "StrategyConfig",
    "MarketContext",
    "StrategyResult",
    "build_context",
    "preflight_filters",
    "evaluate",
]
