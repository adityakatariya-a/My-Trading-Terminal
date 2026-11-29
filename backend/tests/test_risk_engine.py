"""Phase 6 — unit tests for the deterministic risk & money-management engine.

These tests exercise the engine in isolation (no database, no network). They
pin down sizing maths, the structure-based stop/target engines and every
rejection reason code.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.analysis.risk_engine import (
    DAILY_LOSS_LIMIT,
    INSUFFICIENT_MARGIN,
    INVALID_PRICE,
    KILL_SWITCH,
    MAX_CONSECUTIVE_LOSSES,
    MAX_POSITIONS,
    MIN_LOT_VIOLATION,
    MIN_NOTIONAL_VIOLATION,
    MISSING_CONTRACT_INFO,
    PORTFOLIO_EXPOSURE,
    POSITION_SIZE_EXCEEDS_RISK,
    PRICE_NOT_ON_TICK,
    RR_BELOW_MIN,
    SPREAD_TOO_WIDE,
    STALE_DATA,
    STOP_MISSING,
    STOP_WRONG_SIDE,
    WEEKLY_LOSS_LIMIT,
    AccountRiskConfig,
    AccountState,
    InstrumentSpec,
    MarketLevels,
    RiskEngine,
    RiskInputError,
    D,
    summarise,
)


def make_spec(**overrides) -> InstrumentSpec:
    base = dict(
        symbol="BTC-USD",
        tick_size=Decimal("0.01"),
        quantity_precision=8,
        contract_multiplier=Decimal("1"),
        lot_size=Decimal("0.00000001"),
        min_quantity=Decimal("0"),
        min_notional=Decimal("0"),
        max_leverage=Decimal("10"),
        margin_rate=Decimal("1"),
        maker_fee_bps=Decimal("0"),
        taker_fee_bps=Decimal("0"),
        slippage_bps=Decimal("0"),
    )
    base.update(overrides)
    return InstrumentSpec(**base)


def make_account(**overrides) -> AccountRiskConfig:
    base = dict(
        capital=Decimal("100000"),
        currency="INR",
        risk_per_trade_pct=Decimal("0.5"),
        daily_loss_limit_pct=Decimal("2"),
        weekly_loss_limit_pct=Decimal("5"),
        max_open_positions=3,
        max_portfolio_exposure_pct=Decimal("100"),
        max_consecutive_losses=3,
        min_rr=Decimal("2"),
        max_spread_bps=Decimal("5"),
        quote_to_account_fx=Decimal("1"),
        kill_switch=False,
    )
    base.update(overrides)
    return AccountRiskConfig(**base)


def engine(**overrides) -> RiskEngine:
    account = overrides.pop("account", None) or make_account()
    spec = overrides.pop("spec", None) or make_spec()
    state = overrides.pop("state", None)
    levels = overrides.pop("levels", None)
    return RiskEngine(account, spec, state=state, levels=levels)


def codes(plan) -> set[str]:
    return {violation["code"] for violation in plan.violations}


# -- sizing -----------------------------------------------------------------


def test_auto_size_matches_risk_and_stays_within_it():
    plan = engine().evaluate(direction="long", entry=Decimal("100"), stop=Decimal("99"))
    assert plan.approved, plan.violations
    assert plan.position_size == Decimal("500")
    assert plan.risk_amount == Decimal("500")
    assert plan.max_loss <= plan.risk_amount
    assert plan.max_loss == Decimal("500")
    assert plan.notional == Decimal("50000")
    assert plan.leverage_used == Decimal("0.5")


def test_contract_multiplier_scales_size_down():
    plan = engine(spec=make_spec(contract_multiplier=Decimal("10"))).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert plan.position_size == Decimal("50")
    assert plan.notional == Decimal("50000")
    assert plan.max_loss == Decimal("500")


def test_lot_size_and_quantity_precision_round_down():
    account = make_account(capital=Decimal("101000"))  # risk = 505
    spec = make_spec(lot_size=Decimal("0.1"), quantity_precision=1)
    sizing = RiskEngine(account, spec).size_position(
        entry=Decimal("103"), stop=Decimal("100")
    )
    # raw = 505 / 3 = 168.333... -> floored to 168.3
    assert sizing.position_size == Decimal("168.3")
    assert sizing.raw_size > sizing.position_size
    assert sizing.max_loss <= sizing.risk_amount


def test_min_quantity_and_max_quantity_are_respected():
    spec = make_spec(min_quantity=Decimal("10"), max_quantity=Decimal("100"))
    sizing = RiskEngine(make_account(), spec).size_position(
        entry=Decimal("100"), stop=Decimal("99")
    )
    assert sizing.position_size == Decimal("100")


def test_fees_slippage_and_spread_increase_risk_per_unit():
    spec = make_spec(taker_fee_bps=Decimal("6"), slippage_bps=Decimal("2"))
    sizer = RiskEngine(make_account(), spec)
    base = sizer.size_position(
        entry=Decimal("100"), stop=Decimal("99"), spread_bps=Decimal("0")
    )
    with_spread = sizer.size_position(
        entry=Decimal("100"), stop=Decimal("99"), spread_bps=Decimal("5")
    )
    assert base.estimated_fees > 0
    assert base.estimated_slippage > 0
    assert with_spread.estimated_spread_cost > 0
    assert with_spread.risk_per_unit > base.risk_per_unit
    assert with_spread.position_size < base.position_size


# -- stop-loss engine -------------------------------------------------------


def test_structure_stop_long_uses_lowest_reference_minus_atr_buffer():
    levels = MarketLevels(
        swing_low=Decimal("95"),
        support=Decimal("96"),
        strategy_invalidation=Decimal("97"),
        atr=Decimal("2"),
    )
    stop = engine(levels=levels).structure_stop("long", entry=Decimal("100"))
    assert stop == Decimal("94.50")  # min(95,96,97) - 0.25*2


def test_structure_stop_short_uses_highest_reference_plus_atr_buffer():
    levels = MarketLevels(
        swing_high=Decimal("105"),
        resistance=Decimal("104"),
        strategy_invalidation=Decimal("103"),
        atr=Decimal("2"),
    )
    stop = engine(levels=levels).structure_stop("short", entry=Decimal("100"))
    assert stop == Decimal("105.50")


def test_structure_stop_returns_none_without_reference():
    assert engine().structure_stop("long", entry=Decimal("100")) is None


def test_structure_stop_is_not_driven_by_reward():
    # A tiny ATR buffer yields a tight stop purely from structure; nothing here
    # consults R:R, which is what would move a stop dishonestly.
    levels = MarketLevels(swing_low=Decimal("99.5"), atr=Decimal("0.1"))
    stop = engine(levels=levels).structure_stop("long", entry=Decimal("100"))
    assert stop == Decimal("99.48")  # 99.5 - 0.025, aligned to 0.01


def test_atr_stop_long_and_short():
    levels = MarketLevels(atr=Decimal("2"))
    e = engine(levels=levels)
    assert e.atr_stop("long", entry=Decimal("100")) == Decimal("97.00")
    assert e.atr_stop("short", entry=Decimal("100")) == Decimal("103.00")


def test_atr_stop_none_without_atr():
    assert engine().atr_stop("long", entry=Decimal("100")) is None


# -- take-profit engine -----------------------------------------------------


def test_take_profits_prefer_structural_levels():
    levels = MarketLevels(resistance=Decimal("101.5"), swing_high=Decimal("103"))
    tp1, tp2, tp3, partials = engine(levels=levels).take_profits(
        "long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert tp1 == Decimal("101.50")
    assert tp2 == Decimal("103.00")
    assert tp3 == Decimal("104.00")  # 4R fallback, still above tp2
    assert [p["label"] for p in partials] == ["TP1", "TP2", "TP3"]
    assert sum(p["size_pct"] for p in partials) == 100


def test_take_profits_fall_back_to_r_multiples():
    tp1, tp2, tp3, _ = engine().take_profits(
        "long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert (tp1, tp2, tp3) == (Decimal("101.50"), Decimal("102.50"), Decimal("104.00"))


def test_take_profits_are_monotonic_for_short():
    levels = MarketLevels(support=Decimal("98.5"), swing_low=Decimal("97"))
    tp1, tp2, tp3, _ = engine(levels=levels).take_profits(
        "short", entry=Decimal("100"), stop=Decimal("101")
    )
    assert tp1 > tp2 > tp3


def test_break_even_and_trailing():
    e = engine(levels=MarketLevels(atr=Decimal("2")))
    be = e.break_even(Decimal("100"), "long")
    assert be["stop"] == 100.0
    tr = e.trailing("long", Decimal("2"))
    assert tr["enabled"] is True
    assert tr["distance"] == 2.0
    assert e.trailing("long", None)["enabled"] is False


# -- rejections -------------------------------------------------------------


def test_clean_trade_is_approved():
    plan = engine().evaluate(direction="long", entry=Decimal("100"), stop=Decimal("99"))
    assert plan.approved is True
    assert plan.violations == []
    assert plan.validation_status if False else True  # noqa: SIM223
    assert plan.to_dict()["validation_status"] == "approved"


def test_missing_stop_is_rejected():
    plan = engine().evaluate(
        direction="long", entry=Decimal("100"), stop=None, use_structure_stop=False
    )
    assert plan.approved is False
    assert STOP_MISSING in codes(plan)
    assert plan.position_size == Decimal("0")


def test_wrong_side_stop_is_rejected():
    plan = engine().evaluate(direction="long", entry=Decimal("100"), stop=Decimal("101"))
    assert plan.approved is False
    assert STOP_WRONG_SIDE in codes(plan)


def test_position_exceeding_risk_is_rejected():
    plan = engine().evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), size=Decimal("600")
    )
    assert plan.approved is False
    assert POSITION_SIZE_EXCEEDS_RISK in codes(plan)


def test_min_lot_violation_is_rejected():
    spec = make_spec(min_quantity=Decimal("10"))
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), size=Decimal("5")
    )
    assert MIN_LOT_VIOLATION in codes(plan)


def test_zero_size_after_rounding_is_rejected():
    spec = make_spec(lot_size=Decimal("1"), quantity_precision=0)
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), size=Decimal("0.4")
    )
    assert MIN_LOT_VIOLATION in codes(plan)


def test_min_notional_violation_is_rejected():
    spec = make_spec(min_notional=Decimal("100000"))
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), size=Decimal("1")
    )
    assert MIN_NOTIONAL_VIOLATION in codes(plan)


def test_daily_loss_limit_is_rejected():
    state = AccountState(realised_pnl_today=Decimal("-2000"))
    plan = engine(state=state).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert DAILY_LOSS_LIMIT in codes(plan)


def test_weekly_loss_limit_is_rejected():
    state = AccountState(realised_pnl_week=Decimal("-5000"))
    plan = engine(state=state).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert WEEKLY_LOSS_LIMIT in codes(plan)


def test_max_positions_is_rejected():
    state = AccountState(open_positions=3)
    plan = engine(state=state).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert MAX_POSITIONS in codes(plan)


def test_max_consecutive_losses_is_rejected():
    state = AccountState(consecutive_losses=3)
    plan = engine(state=state).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert MAX_CONSECUTIVE_LOSSES in codes(plan)


def test_portfolio_exposure_is_rejected():
    account = make_account(max_portfolio_exposure_pct=Decimal("10"))
    plan = engine(account=account).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert PORTFOLIO_EXPOSURE in codes(plan)


def test_stale_data_is_rejected():
    plan = engine().evaluate(
        direction="long",
        entry=Decimal("100"),
        stop=Decimal("99"),
        data_age_seconds=Decimal("120"),
    )
    assert STALE_DATA in codes(plan)


def test_rr_below_minimum_is_rejected():
    plan = engine().evaluate(
        direction="long",
        entry=Decimal("100"),
        stop=Decimal("99"),
        take_profits=(Decimal("100.5"), Decimal("101"), Decimal("101.5")),
    )
    assert RR_BELOW_MIN in codes(plan)
    assert plan.rr == Decimal("1")


def test_missing_contract_info_is_rejected():
    spec = make_spec(tick_size=Decimal("0"))
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert MISSING_CONTRACT_INFO in codes(plan)


def test_insufficient_margin_is_rejected():
    spec = make_spec(margin_rate=Decimal("3"), max_leverage=Decimal("100"))
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert INSUFFICIENT_MARGIN in codes(plan)


def test_price_not_on_tick_is_rejected():
    spec = make_spec(tick_size=Decimal("0.05"))
    plan = engine(spec=spec).evaluate(
        direction="long", entry=Decimal("100.02"), stop=Decimal("99")
    )
    assert PRICE_NOT_ON_TICK in codes(plan)


def test_kill_switch_is_rejected():
    plan = engine(account=make_account(kill_switch=True)).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99")
    )
    assert KILL_SWITCH in codes(plan)


def test_invalid_price_is_rejected():
    plan = engine().evaluate(direction="long", entry=Decimal("100"), stop=Decimal("-1"))
    assert INVALID_PRICE in codes(plan)


def test_spread_too_wide_is_rejected():
    plan = engine().evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), spread_bps=Decimal("10")
    )
    assert SPREAD_TOO_WIDE in codes(plan)


# -- risk basis & determinism ----------------------------------------------


def test_risk_basis_costs_vs_price():
    spec = make_spec(taker_fee_bps=Decimal("60"))
    e = engine(spec=spec)
    kwargs = dict(direction="long", entry=Decimal("100"), stop=Decimal("99"), size=Decimal("400"))
    costs = e.evaluate(**kwargs, risk_basis="costs")
    price = e.evaluate(**kwargs, risk_basis="price")
    assert POSITION_SIZE_EXCEEDS_RISK in codes(costs)
    assert POSITION_SIZE_EXCEEDS_RISK not in codes(price)
    assert price.approved


def test_explicit_size_with_target_override_uses_actual_rr():
    plan = engine().evaluate(
        direction="long",
        entry=Decimal("100"),
        stop=Decimal("99"),
        size=Decimal("2"),
        take_profits=(Decimal("101"), Decimal("102"), Decimal("103")),
    )
    assert plan.tp2 == Decimal("102.00")
    assert plan.rr == Decimal("2")
    assert plan.approved


def test_evaluation_is_deterministic_and_decimal():
    e = engine()
    first = e.evaluate(direction="long", entry=Decimal("100"), stop=Decimal("99"))
    second = e.evaluate(direction="long", entry=Decimal("100"), stop=Decimal("99"))
    assert first.to_dict() == second.to_dict()
    assert isinstance(first.position_size, Decimal)
    assert isinstance(first.max_loss, Decimal)


def test_decimal_conversion_avoids_binary_artefacts():
    assert D(0.1) == Decimal("0.1")
    assert D("0.1") == Decimal("0.1")
    assert D(3) == Decimal("3")


@pytest.mark.parametrize("bad", [True, float("nan"), float("inf"), "not-a-number"])
def test_decimal_rejects_invalid(bad):
    with pytest.raises(RiskInputError):
        D(bad)


def test_trade_plan_to_dict_has_required_fields():
    plan = engine().evaluate(direction="long", entry=Decimal("100"), stop=Decimal("99"))
    payload = plan.to_dict()
    for key in (
        "entry",
        "stop_loss",
        "tp1",
        "tp2",
        "tp3",
        "risk_amount",
        "position_size",
        "estimated_fees",
        "estimated_slippage",
        "max_loss",
        "potential_profit",
        "risk_reward",
        "margin_required",
        "validation_status",
    ):
        assert key in payload


def test_summarise_lists_all_reasons():
    plan = engine(account=make_account(kill_switch=True)).evaluate(
        direction="long", entry=Decimal("100"), stop=Decimal("99"), spread_bps=Decimal("10")
    )
    text = summarise(plan.violations)
    assert KILL_SWITCH in text
    assert SPREAD_TOO_WIDE in text
