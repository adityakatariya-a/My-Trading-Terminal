"""Deterministic setup scoring.

The score is a transparent weighted sum, never a model output. Each component
is bounded and reported so the UI can show *why* a setup scored what it did.
"""

from __future__ import annotations

from dataclasses import dataclass

COMPONENT_MAX: dict[str, int] = {
    "Trend alignment": 20,
    "Structure quality": 20,
    "Momentum": 15,
    "Volume confirmation": 15,
    "Volatility fit": 10,
    "Cost efficiency": 10,
    "Data quality": 10,
}


@dataclass(frozen=True)
class ScoreInputs:
    direction: str
    trend: str
    structure: str
    rsi: float | None
    macd_histogram: float | None
    relative_volume: float | None
    atr_pct: float | None
    net_edge_bps: float
    cost_bps: float
    data_status: str


def _trend_points(direction: str, trend: str) -> int:
    if trend == "neutral":
        return 8
    return 20 if trend == direction else 0


def _structure_points(direction: str, structure: str) -> int:
    if structure == "neutral":
        return 10
    return 18 if structure == direction else 2


def _momentum_points(inputs: ScoreInputs) -> int:
    points = 0
    if inputs.rsi is not None:
        if inputs.direction == "long":
            if 45 <= inputs.rsi <= 70:
                points += 10
            elif 35 <= inputs.rsi < 45 or 70 < inputs.rsi <= 78:
                points += 6
            else:
                points += 2
        else:
            if 30 <= inputs.rsi <= 55:
                points += 10
            elif 22 <= inputs.rsi < 30 or 55 < inputs.rsi <= 65:
                points += 6
            else:
                points += 2
    if inputs.macd_histogram is not None:
        aligned = (inputs.macd_histogram > 0) == (inputs.direction == "long")
        points += 5 if aligned else 0
    return min(15, points)


def _volume_points(relative_volume: float | None) -> int:
    if relative_volume is None:
        return 5
    if relative_volume >= 1.3:
        return 15
    if relative_volume >= 1.0:
        return 10
    return 4


def _volatility_points(atr_pct: float | None) -> int:
    if atr_pct is None:
        return 5
    if 0.1 <= atr_pct <= 1.5:
        return 10
    if atr_pct < 0.1:
        return 4
    return 6


def _cost_points(net_edge_bps: float, cost_bps: float) -> int:
    if cost_bps <= 0:
        return 10
    ratio = net_edge_bps / cost_bps
    if ratio >= 1.0:
        return 10
    if ratio >= 0.5:
        return 7
    if ratio > 0:
        return 4
    return 0


def _data_points(data_status: str) -> int:
    return {"live": 10, "delayed": 7, "historical": 5}.get(data_status, 3)


def score_setup(inputs: ScoreInputs) -> tuple[int, list[dict[str, int | str]]]:
    components: list[dict[str, int | str]] = [
        {
            "label": "Trend alignment",
            "value": _trend_points(inputs.direction, inputs.trend),
            "max": COMPONENT_MAX["Trend alignment"],
        },
        {
            "label": "Structure quality",
            "value": _structure_points(inputs.direction, inputs.structure),
            "max": COMPONENT_MAX["Structure quality"],
        },
        {
            "label": "Momentum",
            "value": _momentum_points(inputs),
            "max": COMPONENT_MAX["Momentum"],
        },
        {
            "label": "Volume confirmation",
            "value": _volume_points(inputs.relative_volume),
            "max": COMPONENT_MAX["Volume confirmation"],
        },
        {
            "label": "Volatility fit",
            "value": _volatility_points(inputs.atr_pct),
            "max": COMPONENT_MAX["Volatility fit"],
        },
        {
            "label": "Cost efficiency",
            "value": _cost_points(inputs.net_edge_bps, inputs.cost_bps),
            "max": COMPONENT_MAX["Cost efficiency"],
        },
        {
            "label": "Data quality",
            "value": _data_points(inputs.data_status),
            "max": COMPONENT_MAX["Data quality"],
        },
    ]
    total = sum(int(component["value"]) for component in components)
    return max(0, min(100, total)), components
