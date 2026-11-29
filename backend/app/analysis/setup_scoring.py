"""Phase 5 weighted setup score (0–100).

This is a transparent screening score, **not** a probability of profit. The
weights are fixed and published so the UI can explain exactly where the points
came from:

    Trend alignment        20
    Market structure       20
    Entry confirmation     20
    Volume                 15
    Momentum               10
    Risk-to-reward         15
    ---------------------------
    Total                 100

Every component is clamped to its own maximum; the total is the plain sum. The
LLM never touches this module — the number is deterministic code.
"""

from __future__ import annotations

from dataclasses import dataclass

PHASE5_WEIGHTS: dict[str, int] = {
    "Trend alignment": 20,
    "Market structure": 20,
    "Entry confirmation": 20,
    "Volume": 15,
    "Momentum": 10,
    "Risk-to-reward": 15,
}


@dataclass(frozen=True)
class SetupScoreInputs:
    direction: str  # "long" | "short"
    trend: str  # "long" | "short" | "neutral"
    structure: str  # "bullish" | "bearish" | "neutral"
    entry_confirmed: bool
    confirmations: int  # number of independent entry confirmations, 0..4
    relative_volume: float | None
    rsi: float | None
    macd_histogram: float | None
    stoch_k: float | None
    rr: float | None


def _clamp(value: int, maximum: int) -> int:
    return max(0, min(maximum, value))


def _trend_points(direction: str, trend: str) -> int:
    if trend == "neutral":
        return 8
    return PHASE5_WEIGHTS["Trend alignment"] if trend == direction else 0


def _structure_points(direction: str, structure: str) -> int:
    expected = "bullish" if direction == "long" else "bearish"
    if structure == "neutral":
        return 8
    return PHASE5_WEIGHTS["Market structure"] if structure == expected else 0


def _entry_points(confirmed: bool, confirmations: int) -> int:
    if not confirmed:
        return 0
    steps = _clamp(confirmations, 4)
    return _clamp(steps * 5, PHASE5_WEIGHTS["Entry confirmation"])


def _volume_points(relative_volume: float | None) -> int:
    if relative_volume is None:
        return 6
    if relative_volume >= 1.5:
        return 15
    if relative_volume >= 1.2:
        return 12
    if relative_volume >= 1.0:
        return 8
    if relative_volume >= 0.8:
        return 4
    return 0


def _momentum_points(inputs: SetupScoreInputs) -> int:
    points = 0
    if inputs.rsi is not None:
        if inputs.direction == "long":
            if 50 <= inputs.rsi <= 70:
                points += 5
            elif 40 <= inputs.rsi < 50 or 70 < inputs.rsi <= 78:
                points += 3
        else:
            if 30 <= inputs.rsi <= 50:
                points += 5
            elif 22 <= inputs.rsi < 30 or 50 < inputs.rsi <= 60:
                points += 3
    if inputs.macd_histogram is not None:
        aligned = (inputs.macd_histogram > 0) == (inputs.direction == "long")
        points += 3 if aligned else 0
    if inputs.stoch_k is not None:
        if inputs.direction == "long" and inputs.stoch_k >= 50:
            points += 2
        elif inputs.direction == "short" and inputs.stoch_k <= 50:
            points += 2
    return _clamp(points, PHASE5_WEIGHTS["Momentum"])


def _rr_points(rr: float | None) -> int:
    if rr is None or rr <= 0:
        return 0
    if rr >= 2.0:
        return 15
    if rr >= 1.5:
        return 12
    if rr >= 1.2:
        return 9
    if rr >= 1.0:
        return 5
    return 0


def score_setup(
    inputs: SetupScoreInputs,
) -> tuple[int, list[dict[str, int | str]]]:
    components: list[dict[str, int | str]] = [
        {
            "label": "Trend alignment",
            "value": _trend_points(inputs.direction, inputs.trend),
            "max": PHASE5_WEIGHTS["Trend alignment"],
        },
        {
            "label": "Market structure",
            "value": _structure_points(inputs.direction, inputs.structure),
            "max": PHASE5_WEIGHTS["Market structure"],
        },
        {
            "label": "Entry confirmation",
            "value": _entry_points(inputs.entry_confirmed, inputs.confirmations),
            "max": PHASE5_WEIGHTS["Entry confirmation"],
        },
        {
            "label": "Volume",
            "value": _volume_points(inputs.relative_volume),
            "max": PHASE5_WEIGHTS["Volume"],
        },
        {
            "label": "Momentum",
            "value": _momentum_points(inputs),
            "max": PHASE5_WEIGHTS["Momentum"],
        },
        {
            "label": "Risk-to-reward",
            "value": _rr_points(inputs.rr),
            "max": PHASE5_WEIGHTS["Risk-to-reward"],
        },
    ]
    total = sum(int(component["value"]) for component in components)
    return _clamp(total, 100), components


__all__ = ["PHASE5_WEIGHTS", "SetupScoreInputs", "score_setup"]
