"""Deterministic analysis engine.

Given a verified candle series, this module computes indicators, classifies
structure, proposes candidate setups, scores them, applies hard gates (cost,
reward-to-risk, spread, score) and returns either a fully specified setup or an
explicit ``no_trade`` decision with reasons.

Design constraints:
  * No I/O and no randomness — the same candles always produce the same result.
  * A trade is never emitted without a stop loss on the correct side.
  * Cost drag (fees + slippage + spread) is subtracted before any edge is
    reported, so an unprofitable scalp is surfaced as ``no_trade``.
  * The LLM is never involved: this module is the only source of risk numbers.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from app.analysis import indicators as ind
from app.analysis.indicators import Bar
from app.analysis.scoring import ScoreInputs, score_setup

INDICATOR_SET_VERSION = "1.0.0"

STRATEGY_LABELS: dict[str, str] = {
    "ema_pullback": "EMA pullback",
    "range_breakout_retest": "Range breakout retest",
    "vwap_mean_reversion": "VWAP mean reversion",
    "liquidity_sweep_reversal": "Liquidity sweep reversal",
}

EXPIRY_MINUTES: dict[str, int] = {
    "1m": 15,
    "3m": 20,
    "5m": 30,
    "15m": 45,
    "1h": 120,
    "1d": 1440,
}

MIN_BARS = 60


@dataclass(frozen=True)
class RiskContext:
    capital_minor: int
    risk_per_trade_bps: int
    fx_usd_inr: float


@dataclass(frozen=True)
class GateConfig:
    fee_bps: float = 60.0
    slippage_bps: float = 2.0
    min_score: int = 65
    min_net_edge_bps: float = 20.0
    min_rr: float = 1.2
    max_spread_bps: float = 5.0
    strategies: tuple[str, ...] = tuple(STRATEGY_LABELS)

    @property
    def round_trip_cost_bps(self) -> float:
        return 2 * (self.fee_bps + self.slippage_bps)


@dataclass
class Candidate:
    strategy: str
    label: str
    direction: str
    entry: float
    stop: float
    take_profits: list[dict]
    score: int
    components: list[dict]
    net_edge_bps: float
    cost_bps: float
    invalidation: str


@dataclass
class AnalysisOutcome:
    decision: str
    score: int | None
    reference_price: float
    indicators: list[dict]
    structure: list[dict]
    levels: list[dict]
    no_trade_reasons: list[dict] = field(default_factory=list)
    setup: dict | None = None
    data_snapshot_hash: str = ""
    as_of: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


def _round_price(value: float) -> float:
    if value >= 1000:
        return round(value, 2)
    if value >= 1:
        return round(value, 4)
    return round(value, 6)


def _last(values: list[float | None]) -> float | None:
    for value in reversed(values):
        if value is not None:
            return value
    return None


def snapshot_hash(
    symbol: str, timeframe: str, provider: str, bars: list[Bar], as_of: datetime
) -> str:
    payload = "|".join(
        [
            symbol,
            timeframe,
            provider,
            str(len(bars)),
            f"{bars[-1].close:.10f}",
            f"{bars[-1].volume:.10f}",
            as_of.isoformat(),
        ]
    )
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def _indicator_rows(ctx: dict) -> list[dict]:
    ema9, ema21, ema50 = ctx["ema9"], ctx["ema21"], ctx["ema50"]
    trend = ctx["trend"]
    state = "bullish" if trend == "long" else "bearish" if trend == "short" else "neutral"
    rows = [
        {
            "key": "ema",
            "label": "EMA 9 / 21 / 50",
            "value": f"{ema9:,.2f} / {ema21:,.2f} / {ema50:,.2f}"
            if None not in (ema9, ema21, ema50)
            else "—",
            "state": state,
            "note": "Fast above slow — trend aligned"
            if trend == "long"
            else "Fast below slow — trend aligned"
            if trend == "short"
            else "EMAs interleaved — no trend",
            "warmup": "50 bars",
        },
        {
            "key": "vwap",
            "label": "Session VWAP",
            "value": f"{ctx['vwap']:,.2f}" if ctx["vwap"] is not None else "—",
            "state": "bullish"
            if ctx["vwap"] is not None and ctx["close"] >= ctx["vwap"]
            else "bearish",
            "note": f"Price {(ctx['close'] / ctx['vwap'] - 1) * 100:+.2f}% vs VWAP"
            if ctx["vwap"]
            else "VWAP unavailable",
            "warmup": "session",
        },
        {
            "key": "rsi",
            "label": "RSI 14",
            "value": f"{ctx['rsi']:.1f}" if ctx["rsi"] is not None else "—",
            "state": "bullish"
            if ctx["rsi"] is not None and ctx["rsi"] > 55
            else "bearish"
            if ctx["rsi"] is not None and ctx["rsi"] < 45
            else "neutral",
            "note": "Momentum reading",
            "warmup": "14 bars",
        },
        {
            "key": "macd",
            "label": "MACD 12/26/9",
            "value": f"{ctx['macd']:,.2f} / {ctx['macd_signal']:,.2f} / {ctx['macd_hist']:+,.2f}"
            if None not in (ctx["macd"], ctx["macd_signal"], ctx["macd_hist"])
            else "—",
            "state": "bullish"
            if ctx["macd_hist"] is not None and ctx["macd_hist"] > 0
            else "bearish"
            if ctx["macd_hist"] is not None and ctx["macd_hist"] < 0
            else "neutral",
            "note": "Histogram sign shows momentum",
            "warmup": "35 bars",
        },
        {
            "key": "atr",
            "label": "ATR 14",
            "value": f"{ctx['atr']:,.2f}" if ctx["atr"] is not None else "—",
            "state": "neutral",
            "note": f"{ctx['atr_pct']:.2f}% of price"
            if ctx["atr_pct"] is not None
            else "Insufficient data",
            "warmup": "14 bars",
        },
        {
            "key": "bb",
            "label": "Bollinger 20/2",
            "value": f"{ctx['bb_lower']:,.2f} – {ctx['bb_upper']:,.2f}"
            if ctx["bb_lower"] is not None and ctx["bb_upper"] is not None
            else "—",
            "state": "neutral",
            "note": f"Width percentile {ctx['bb_width_pct']:.0f}"
            if ctx["bb_width_pct"] is not None
            else "Insufficient data",
            "warmup": "20 bars",
        },
        {
            "key": "volume",
            "label": "Relative volume",
            "value": f"{ctx['relative_volume']:.2f}×"
            if ctx["relative_volume"] is not None
            else "—",
            "state": "bullish"
            if ctx["relative_volume"] is not None and ctx["relative_volume"] >= 1.3
            else "neutral",
            "note": "Versus 20-bar average",
            "warmup": "20 bars",
        },
    ]
    return rows


def _structure_rows(ctx: dict, bars: list[Bar]) -> list[dict]:
    sequence = ind.higher_highs_lows(bars, 10)
    trend_tone = (
        "bullish" if sequence == "bullish" else "bearish" if sequence == "bearish" else "neutral"
    )
    return [
        {
            "label": "Trend sequence",
            "value": sequence.replace("bullish", "Higher highs / higher lows").replace(
                "bearish", "Lower highs / lower lows"
            ),
            "tone": trend_tone,
            "detail": "Last 20 bars",
        },
        {
            "label": "EMA stack",
            "value": "9 > 21 > 50"
            if ctx["trend"] == "long"
            else "9 < 21 < 50"
            if ctx["trend"] == "short"
            else "Mixed",
            "tone": "bullish"
            if ctx["trend"] == "long"
            else "bearish"
            if ctx["trend"] == "short"
            else "neutral",
            "detail": "Fast/mid/slow alignment",
        },
        {
            "label": "Volatility regime",
            "value": "Compressed"
            if (ctx["bb_width_pct"] or 50) <= 30
            else "Expanded"
            if (ctx["bb_width_pct"] or 50) >= 70
            else "Normal",
            "tone": "info",
            "detail": f"Bollinger width percentile {ctx['bb_width_pct']:.0f}"
            if ctx["bb_width_pct"] is not None
            else "Insufficient data",
        },
        {
            "label": "Last close",
            "value": f"{ctx['close']:,.4f}",
            "tone": "info",
            "detail": f"ATR {ctx['atr']:.4f}" if ctx["atr"] is not None else "—",
        },
    ]


def _levels(bars: list[Bar], atr_value: float | None, price: float) -> list[dict]:
    if atr_value is None or len(bars) < 20:
        return []
    tolerance = max(atr_value * 0.15, price * 0.0005)
    highs = [bar.high for bar in bars[-60:]]
    lows = [bar.low for bar in bars[-60:]]
    raw: list[tuple[str, float]] = []
    for window in (20, 40, 60):
        if len(bars) >= window:
            raw.append(("resistance", max(b.high for b in bars[-window:])))
            raw.append(("support", min(b.low for b in bars[-window:])))
    clustered: list[tuple[str, float, int]] = []
    for kind, value in raw:
        merged = False
        for index, (existing_kind, existing_value, touches) in enumerate(clustered):
            if existing_kind == kind and abs(existing_value - value) <= tolerance:
                clustered[index] = (
                    kind,
                    (existing_value + value) / 2,
                    touches + 1,
                )
                merged = True
                break
        if not merged:
            clustered.append((kind, value, 1))

    levels: list[dict] = []
    for kind, value, touches in clustered:
        if kind == "resistance" and value <= price:
            continue
        if kind == "support" and value >= price:
            continue
        strength = "strong" if touches >= 3 else "moderate" if touches == 2 else "weak"
        levels.append(
            {
                "kind": kind,
                "price": _round_price(value),
                "strength": strength,
                "touches": touches,
                "note": f"{kind.capitalize()} from {touches} swing cluster(s)",
            }
        )
    levels.sort(key=lambda item: item["price"], reverse=True)
    return levels[:6]


def _take_profits(
    direction: str,
    entry: float,
    stop: float,
    levels: list[dict],
) -> list[dict]:
    risk = abs(entry - stop)
    if risk <= 0:
        return []
    sign = 1 if direction == "long" else -1

    structural: float | None = None
    for level in levels:
        if direction == "long" and level["kind"] == "resistance" and level["price"] > entry:
            rr = (level["price"] - entry) / risk
            if 0.8 <= rr <= 1.6:
                structural = level["price"]
            break
        if direction == "short" and level["kind"] == "support" and level["price"] < entry:
            rr = (entry - level["price"]) / risk
            if 0.8 <= rr <= 1.6:
                structural = level["price"]
            break

    first = structural if structural is not None else entry + sign * 1.2 * risk
    second = max(
        entry + sign * 2.1 * risk,
        first + sign * 0.9 * risk,
        key=lambda value: (value - entry) * sign,
    )
    third = max(
        entry + sign * 3.0 * risk,
        second + sign * 0.9 * risk,
        key=lambda value: (value - entry) * sign,
    )
    return [
        {
            "label": "TP1",
            "price": _round_price(first),
            "rr": round(abs(first - entry) / risk, 2),
            "size_pct": 50,
        },
        {
            "label": "TP2",
            "price": _round_price(second),
            "rr": round(abs(second - entry) / risk, 2),
            "size_pct": 30,
        },
        {
            "label": "TP3",
            "price": _round_price(third),
            "rr": round(abs(third - entry) / risk, 2),
            "size_pct": 20,
        },
    ]


def _build_context(bars: list[Bar]) -> dict:
    closes = [bar.close for bar in bars]
    highs = [bar.high for bar in bars]
    lows = [bar.low for bar in bars]
    volumes = [bar.volume for bar in bars]

    ema9 = _last(ind.ema(closes, 9))
    ema21 = _last(ind.ema(closes, 21))
    ema50 = _last(ind.ema(closes, 50))
    if ema9 is None or ema21 is None or ema50 is None:
        trend = "neutral"
    elif ema9 > ema21 > ema50:
        trend = "long"
    elif ema9 < ema21 < ema50:
        trend = "short"
    else:
        trend = "neutral"

    macd_line, macd_signal, macd_hist = ind.macd(closes)
    _, bb_upper, bb_lower = ind.bollinger(closes)
    widths = [
        (u - l) / ((u + l) / 2) * 100
        for u, l in zip(bb_upper, bb_lower, strict=True)
        if u is not None and l is not None
    ]
    current_width = widths[-1] if widths else None
    atr_series = ind.atr(bars)
    atr_value = _last(atr_series)
    close = closes[-1]

    return {
        "close": close,
        "high": highs[-1],
        "low": lows[-1],
        "open": bars[-1].open,
        "trend": trend,
        "ema9": ema9,
        "ema21": ema21,
        "ema50": ema50,
        "rsi": _last(ind.rsi(closes)),
        "macd": _last(macd_line),
        "macd_signal": _last(macd_signal),
        "macd_hist": _last(macd_hist),
        "atr": atr_value,
        "atr_pct": (atr_value / close * 100) if atr_value and close else None,
        "vwap": _last(ind.session_vwap(bars)),
        "bb_upper": _last(bb_upper),
        "bb_lower": _last(bb_lower),
        "bb_width_pct": ind.percentile_rank(widths[:-1], current_width)
        if current_width is not None and len(widths) > 1
        else None,
        "relative_volume": ind.relative_volume(volumes),
        "swing_high": ind.swing_high(bars, 20),
        "swing_low": ind.swing_low(bars, 20),
        "prior_high": ind.swing_high(bars[:-1], 20),
        "prior_low": ind.swing_low(bars[:-1], 20),
    }


def _candidate_ema_pullback(ctx: dict) -> tuple[str, float, float] | None:
    atr_value = ctx["atr"]
    if atr_value is None or ctx["ema21"] is None or ctx["rsi"] is None:
        return None
    distance = abs(ctx["close"] - ctx["ema21"])
    if distance > atr_value * 0.75:
        return None
    if ctx["trend"] == "long" and 40 <= ctx["rsi"] <= 72:
        stop = min(ctx["swing_low"] or ctx["close"], ctx["ema50"] or ctx["close"])
        stop -= atr_value * 0.1
        return "long", ctx["close"], stop
    if ctx["trend"] == "short" and 28 <= ctx["rsi"] <= 60:
        stop = max(ctx["swing_high"] or ctx["close"], ctx["ema50"] or ctx["close"])
        stop += atr_value * 0.1
        return "short", ctx["close"], stop
    return None


def _candidate_breakout(ctx: dict) -> tuple[str, float, float] | None:
    atr_value = ctx["atr"]
    rel_volume = ctx["relative_volume"]
    if atr_value is None or rel_volume is None or rel_volume < 1.3:
        return None
    if ctx["prior_high"] is None or ctx["prior_low"] is None:
        return None
    if ctx["close"] > ctx["prior_high"]:
        return "long", ctx["close"], ctx["prior_high"] - atr_value * 0.5
    if ctx["close"] < ctx["prior_low"]:
        return "short", ctx["close"], ctx["prior_low"] + atr_value * 0.5
    return None


def _candidate_vwap_reversion(ctx: dict) -> tuple[str, float, float] | None:
    atr_value = ctx["atr"]
    vwap = ctx["vwap"]
    rsi_value = ctx["rsi"]
    if atr_value is None or vwap is None or rsi_value is None:
        return None
    deviation = ctx["close"] - vwap
    if deviation <= -1.5 * atr_value and rsi_value < 38:
        return "long", ctx["close"], ctx["close"] - atr_value
    if deviation >= 1.5 * atr_value and rsi_value > 62:
        return "short", ctx["close"], ctx["close"] + atr_value
    return None


def _candidate_sweep(ctx: dict) -> tuple[str, float, float] | None:
    atr_value = ctx["atr"]
    if atr_value is None or ctx["swing_low"] is None or ctx["swing_high"] is None:
        return None
    if ctx["low"] < ctx["swing_low"] and ctx["close"] > ctx["swing_low"] and ctx["close"] > ctx["open"]:
        return "long", ctx["close"], ctx["low"] - atr_value * 0.2
    if ctx["high"] > ctx["swing_high"] and ctx["close"] < ctx["swing_high"] and ctx["close"] < ctx["open"]:
        return "short", ctx["close"], ctx["high"] + atr_value * 0.2
    return None


_CANDIDATE_BUILDERS = {
    "ema_pullback": _candidate_ema_pullback,
    "range_breakout_retest": _candidate_breakout,
    "vwap_mean_reversion": _candidate_vwap_reversion,
    "liquidity_sweep_reversal": _candidate_sweep,
}


def _evaluate_candidate(
    ctx: dict,
    strategy: str,
    proposal: tuple[str, float, float],
    levels: list[dict],
    gates: GateConfig,
    spread_bps: float,
    data_status: str,
) -> Candidate | None:
    direction, entry, stop = proposal
    if direction == "long" and stop >= entry:
        return None
    if direction == "short" and stop <= entry:
        return None
    if entry <= 0 or stop <= 0:
        return None

    take_profits = _take_profits(direction, entry, stop, levels)
    if len(take_profits) != 3:
        return None

    cost_bps = gates.round_trip_cost_bps + max(spread_bps, 0.0)
    tp2 = take_profits[1]["price"]
    gross_edge_bps = abs(tp2 - entry) / entry * 10_000
    net_edge_bps = gross_edge_bps - cost_bps

    structure = ind.higher_highs_lows(
        [Bar(b.open, b.high, b.low, b.close, b.volume) for b in ctx["_bars"]], 10
    )
    score, components = score_setup(
        ScoreInputs(
            direction=direction,
            trend=ctx["trend"],
            structure=structure,
            rsi=ctx["rsi"],
            macd_histogram=ctx["macd_hist"],
            relative_volume=ctx["relative_volume"],
            atr_pct=ctx["atr_pct"],
            net_edge_bps=net_edge_bps,
            cost_bps=cost_bps,
            data_status=data_status,
        )
    )

    invalidation = (
        f"Close below {_round_price(stop):,.4f} invalidates the setup"
        if direction == "long"
        else f"Close above {_round_price(stop):,.4f} invalidates the setup"
    )

    return Candidate(
        strategy=strategy,
        label=STRATEGY_LABELS[strategy],
        direction=direction,
        entry=_round_price(entry),
        stop=_round_price(stop),
        take_profits=take_profits,
        score=score,
        components=components,
        net_edge_bps=round(net_edge_bps, 2),
        cost_bps=round(cost_bps, 2),
        invalidation=invalidation,
    )


def _gate_violations(
    candidate: Candidate, gates: GateConfig, spread_bps: float
) -> list[dict]:
    reasons: list[dict] = []
    if spread_bps > gates.max_spread_bps:
        reasons.append(
            {
                "code": "SPREAD_TOO_WIDE",
                "detail": f"spread {spread_bps:.2f} bps exceeds {gates.max_spread_bps:.2f} bps cap",
            }
        )
    if candidate.net_edge_bps < gates.min_net_edge_bps:
        reasons.append(
            {
                "code": "EDGE_BELOW_COSTS",
                "detail": (
                    f"net edge {candidate.net_edge_bps:.1f} bps after "
                    f"{candidate.cost_bps:.1f} bps costs is below the "
                    f"{gates.min_net_edge_bps:.1f} bps minimum"
                ),
            }
        )
    tp2_rr = candidate.take_profits[1]["rr"]
    if tp2_rr < gates.min_rr:
        reasons.append(
            {
                "code": "RR_BELOW_MIN",
                "detail": f"TP2 reward {tp2_rr:.2f}R is below the {gates.min_rr:.2f}R minimum",
            }
        )
    if candidate.score < gates.min_score:
        reasons.append(
            {
                "code": "SCORE_BELOW_MIN",
                "detail": f"score {candidate.score} is below the {gates.min_score} minimum",
            }
        )
    return reasons


def _position_size(
    entry: float, stop: float, risk: RiskContext
) -> float:
    risk_amount_major = (risk.capital_minor / 100) * (risk.risk_per_trade_bps / 10_000)
    stop_distance_usd = abs(entry - stop)
    if stop_distance_usd <= 0 or risk.fx_usd_inr <= 0:
        return 0.0
    units = risk_amount_major / (stop_distance_usd * risk.fx_usd_inr)
    return round(units, 8)


def analyse(
    *,
    symbol: str,
    timeframe: str,
    bars: list[Bar],
    provider: str,
    data_status: str,
    spread_bps: float,
    gates: GateConfig,
    risk: RiskContext,
    strategy_key: str | None = None,
    as_of: datetime | None = None,
) -> AnalysisOutcome:
    if len(bars) < MIN_BARS:
        raise ValueError(
            f"need at least {MIN_BARS} candles, received {len(bars)}"
        )

    moment = as_of or datetime.now(timezone.utc)
    ctx = _build_context(bars)
    ctx["_bars"] = bars
    levels = _levels(bars, ctx["atr"], ctx["close"])
    indicators = _indicator_rows(ctx)
    structure = _structure_rows(ctx, bars)
    reference_price = _round_price(ctx["close"])

    selected = (
        (strategy_key,) if strategy_key in _CANDIDATE_BUILDERS else gates.strategies
    )
    candidates: list[Candidate] = []
    for key in selected:
        builder = _CANDIDATE_BUILDERS.get(key)
        if builder is None:
            continue
        proposal = builder(ctx)
        if proposal is None:
            continue
        candidate = _evaluate_candidate(
            ctx, key, proposal, levels, gates, spread_bps, data_status
        )
        if candidate is not None:
            candidates.append(candidate)

    if not candidates:
        return AnalysisOutcome(
            decision="no_trade",
            score=None,
            reference_price=reference_price,
            indicators=indicators,
            structure=structure,
            levels=levels,
            no_trade_reasons=[
                {
                    "code": "NO_SETUP",
                    "detail": "No enabled strategy produced a valid setup on this series.",
                }
            ],
            data_snapshot_hash=snapshot_hash(symbol, timeframe, provider, bars, moment),
            as_of=moment,
        )

    candidates.sort(key=lambda item: (item.net_edge_bps, item.score), reverse=True)
    best = candidates[0]
    violations = _gate_violations(best, gates, spread_bps)

    if violations:
        return AnalysisOutcome(
            decision="no_trade",
            score=best.score,
            reference_price=reference_price,
            indicators=indicators,
            structure=structure,
            levels=levels,
            no_trade_reasons=violations,
            data_snapshot_hash=snapshot_hash(symbol, timeframe, provider, bars, moment),
            as_of=moment,
        )

    size = _position_size(best.entry, best.stop, risk)
    if size <= 0:
        return AnalysisOutcome(
            decision="no_trade",
            score=best.score,
            reference_price=reference_price,
            indicators=indicators,
            structure=structure,
            levels=levels,
            no_trade_reasons=[
                {
                    "code": "SIZE_ZERO",
                    "detail": "Risk limit is too small to size a position at this stop distance.",
                }
            ],
            data_snapshot_hash=snapshot_hash(symbol, timeframe, provider, bars, moment),
            as_of=moment,
        )

    expiry_minutes = EXPIRY_MINUTES.get(timeframe, 60)
    return AnalysisOutcome(
        decision="long_setup" if best.direction == "long" else "short_setup",
        score=best.score,
        reference_price=reference_price,
        indicators=indicators,
        structure=structure,
        levels=levels,
        no_trade_reasons=[],
        setup={
            "direction": best.direction,
            "strategy": best.strategy,
            "strategy_label": best.label,
            "entry": best.entry,
            "stop": best.stop,
            "take_profits": best.take_profits,
            "size": size,
            "score": best.score,
            "score_components": best.components,
            "net_edge_bps": best.net_edge_bps,
            "cost_bps": best.cost_bps,
            "invalidation": best.invalidation,
            "expires_at": moment + timedelta(minutes=expiry_minutes),
        },
        data_snapshot_hash=snapshot_hash(symbol, timeframe, provider, bars, moment),
        as_of=moment,
    )
