"""Multi-timeframe scalping analysis.

Roles, from slowest to fastest:

===========  ===============================  ==========================
Timeframe    Role                              How it is used
===========  ===============================  ==========================
1h           Broad market context              must not oppose the trade
15m          Directional bias                  must agree with 1h
5m           Setup formation                   strategies run here
3m           Entry confirmation                must agree or be neutral
1m           Precise entry confirmation        must agree or be neutral
===========  ===============================  ==========================

A signal is only promoted to a trade when the slow timeframes agree. Missing
timeframes are reported, never synthesised — the engine returns ``no_trade``
rather than inventing context it does not have.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping, Sequence

from app.analysis.indicators import Bar
from app.analysis.strategies import (
    STRATEGIES,
    StrategyConfig,
    StrategyResult,
    build_context,
    evaluate,
)

TIMEFRAME_ROLES: dict[str, str] = {
    "1h": "context",
    "15m": "bias",
    "5m": "setup",
    "3m": "confirmation",
    "1m": "entry",
}

TIMEFRAME_WEIGHTS: dict[str, int] = {
    "1h": 30,
    "15m": 25,
    "5m": 20,
    "3m": 15,
    "1m": 10,
}

REQUIRED_TIMEFRAMES = tuple(TIMEFRAME_ROLES)

SETUP_TIMEFRAME = "5m"
CONFIRMATION_TIMEFRAMES = ("3m", "1m")
BIAS_TIMEFRAMES = ("1h", "15m")


@dataclass(frozen=True)
class TimeframeView:
    timeframe: str
    role: str
    bias: str  # "long" | "short" | "neutral"
    trend: str
    structure: str
    price: float
    atr_pct: float
    bars: int

    def to_dict(self) -> dict:
        return {
            "timeframe": self.timeframe,
            "role": self.role,
            "bias": self.bias,
            "trend": self.trend,
            "structure": self.structure,
            "price": self.price,
            "atr_pct": round(self.atr_pct, 4),
            "bars": self.bars,
        }


@dataclass
class MTFOutcome:
    instrument: str
    decision: str  # "long_setup" | "short_setup" | "no_trade"
    bias: str  # "long" | "short" | "none"
    alignment: int
    timeframes: list[TimeframeView]
    signal: StrategyResult | None = None
    score: int | None = None
    reasons: list[dict] = field(default_factory=list)
    expiry_conditions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "instrument": self.instrument,
            "decision": self.decision,
            "bias": self.bias,
            "alignment": self.alignment,
            "timeframes": [view.to_dict() for view in self.timeframes],
            "signal": self.signal.to_dict() if self.signal else None,
            "score": self.score,
            "reasons": self.reasons,
            "expiry_conditions": self.expiry_conditions,
        }


def timeframe_bias(bars: Sequence[Bar], timeframe: str, config: StrategyConfig) -> TimeframeView:
    """Classify one timeframe as long, short or neutral."""
    ctx = build_context(
        instrument="",
        timeframe=timeframe,
        bars=bars,
        config=config,
    )
    trend = ctx.trend
    structure = ctx.structure
    if trend == "long" and structure in ("bullish", "neutral"):
        bias = "long"
    elif trend == "short" and structure in ("bearish", "neutral"):
        bias = "short"
    elif trend == "neutral" and structure == "bullish":
        bias = "long"
    elif trend == "neutral" and structure == "bearish":
        bias = "short"
    else:
        bias = "neutral"
    return TimeframeView(
        timeframe=timeframe,
        role=TIMEFRAME_ROLES.get(timeframe, "unknown"),
        bias=bias,
        trend=trend,
        structure=structure,
        price=ctx.price,
        atr_pct=ctx.atr_pct,
        bars=len(bars),
    )


def _alignment(direction: str, views: Mapping[str, TimeframeView]) -> int:
    total = 0
    for timeframe, weight in TIMEFRAME_WEIGHTS.items():
        view = views.get(timeframe)
        if view is None:
            continue
        if view.bias == direction:
            total += weight
        elif view.bias == "neutral":
            total += weight // 2
    return total


def analyse_mtf(
    *,
    instrument: str,
    bars_by_timeframe: Mapping[str, Sequence[Bar]],
    config: StrategyConfig,
    data_status: str = "live",
    strategy: str | None = None,
    min_alignment: int = 60,
) -> MTFOutcome:
    """Combine timeframes and run the setup-timeframe strategies.

    Returns ``no_trade`` with explicit reasons whenever a required timeframe is
    missing, the higher timeframes disagree, or no strategy produces a signal.
    """
    views: dict[str, TimeframeView] = {}
    missing: list[str] = []
    for timeframe in REQUIRED_TIMEFRAMES:
        bars = bars_by_timeframe.get(timeframe)
        if not bars:
            missing.append(timeframe)
            continue
        views[timeframe] = timeframe_bias(bars, timeframe, config)

    ordered_views = [views[tf] for tf in REQUIRED_TIMEFRAMES if tf in views]
    if missing:
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias="none",
            alignment=0,
            timeframes=ordered_views,
            reasons=[
                {
                    "code": "MISSING_TIMEFRAME",
                    "detail": f"No candles for {', '.join(missing)} — context not invented.",
                }
            ],
        )

    bias_tf = views["1h"]
    direction_tf = views["15m"]
    if bias_tf.bias == "neutral" or direction_tf.bias == "neutral":
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias="none",
            alignment=0,
            timeframes=ordered_views,
            reasons=[
                {
                    "code": "NO_DIRECTIONAL_BIAS",
                    "detail": "1h or 15m context is neutral; no directional trade.",
                }
            ],
        )
    if bias_tf.bias != direction_tf.bias:
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias="none",
            alignment=0,
            timeframes=ordered_views,
            reasons=[
                {
                    "code": "MTF_CONFLICT",
                    "detail": (
                        f"1h bias {bias_tf.bias} conflicts with 15m bias {direction_tf.bias}."
                    ),
                }
            ],
        )

    direction = bias_tf.bias
    alignment = _alignment(direction, views)
    if alignment < min_alignment:
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias=direction,
            alignment=alignment,
            timeframes=ordered_views,
            reasons=[
                {
                    "code": "MTF_ALIGNMENT_LOW",
                    "detail": f"Alignment {alignment} is below the {min_alignment} minimum.",
                }
            ],
        )

    setup_bars = bars_by_timeframe["5m"]
    results = evaluate(
        instrument=instrument,
        timeframe=SETUP_TIMEFRAME,
        bars=setup_bars,
        config=config,
        data_status=data_status,
        strategies=[strategy] if strategy else None,
    )
    matching = [
        result
        for result in results
        if result.status == "signal" and result.direction == direction
    ]
    if not matching:
        reasons: list[dict] = []
        for result in results:
            for reason in result.reasons:
                reasons.append(
                    {
                        "code": reason["code"],
                        "detail": f"{result.strategy_label}: {reason['detail']}",
                    }
                )
        if not reasons:
            reasons = [
                {
                    "code": "NO_SETUP",
                    "detail": "No strategy produced a signal aligned with the bias.",
                }
            ]
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias=direction,
            alignment=alignment,
            timeframes=ordered_views,
            score=max((result.score for result in results), default=None),
            reasons=reasons,
        )

    best = max(matching, key=lambda result: (result.score, result.rr or 0))
    if best.score < config.min_score:
        return MTFOutcome(
            instrument=instrument,
            decision="no_trade",
            bias=direction,
            alignment=alignment,
            timeframes=ordered_views,
            signal=best,
            score=best.score,
            reasons=[
                {
                    "code": "SCORE_BELOW_MIN",
                    "detail": f"Score {best.score} < {config.min_score} minimum.",
                }
            ],
        )

    return MTFOutcome(
        instrument=instrument,
        decision="long_setup" if direction == "long" else "short_setup",
        bias=direction,
        alignment=alignment,
        timeframes=ordered_views,
        signal=best,
        score=best.score,
        reasons=[],
        expiry_conditions=best.expiry_conditions,
    )


__all__ = [
    "TIMEFRAME_ROLES",
    "TIMEFRAME_WEIGHTS",
    "REQUIRED_TIMEFRAMES",
    "TimeframeView",
    "MTFOutcome",
    "timeframe_bias",
    "analyse_mtf",
    "STRATEGIES",
]
