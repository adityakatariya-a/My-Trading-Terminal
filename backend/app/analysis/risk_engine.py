"""Phase 6 — professional risk and money-management engine.

This module is the **final authority** before any paper trade is opened. It is
independent of the strategy layer and of the LLM: it takes prices, an instrument
specification, an account configuration and the observed loss history, and it
returns either a fully specified, validated trade or an explicit rejection with
machine-readable reason codes.

Everything that touches money uses :class:`decimal.Decimal`. Floats are only
accepted at the boundary and are converted through their shortest repr, so the
authoritative arithmetic never sees binary rounding error.

Sizing is never the naive ``risk / |entry - stop|``. It adapts to the
instrument's contract multiplier, lot size, quantity precision, tick size, fees,
slippage, spread, leverage/margin and the quote-to-account currency conversion.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import (
    ROUND_DOWN,
    ROUND_HALF_UP,
    Decimal,
    InvalidOperation,
    getcontext,
)
from typing import Iterable, Sequence

getcontext().prec = 28

ZERO = Decimal("0")
ONE = Decimal("1")
BPS = Decimal("10_000")
PCT = Decimal("100")

# -- reason codes ------------------------------------------------------------

STOP_MISSING = "STOP_MISSING"
STOP_WRONG_SIDE = "STOP_WRONG_SIDE"
POSITION_SIZE_EXCEEDS_RISK = "POSITION_SIZE_EXCEEDS_RISK"
MIN_LOT_VIOLATION = "MIN_LOT_VIOLATION"
MIN_NOTIONAL_VIOLATION = "MIN_NOTIONAL_VIOLATION"
DAILY_LOSS_LIMIT = "DAILY_LOSS_LIMIT"
WEEKLY_LOSS_LIMIT = "WEEKLY_LOSS_LIMIT"
MAX_POSITIONS = "MAX_POSITIONS"
MAX_CONSECUTIVE_LOSSES = "MAX_CONSECUTIVE_LOSSES"
PORTFOLIO_EXPOSURE = "PORTFOLIO_EXPOSURE"
STALE_DATA = "STALE_DATA"
RR_BELOW_MIN = "RR_BELOW_MIN"
MISSING_CONTRACT_INFO = "MISSING_CONTRACT_INFO"
INSUFFICIENT_MARGIN = "INSUFFICIENT_MARGIN"
PRICE_NOT_ON_TICK = "PRICE_NOT_ON_TICK"
KILL_SWITCH = "KILL_SWITCH"
INVALID_PRICE = "INVALID_PRICE"
SPREAD_TOO_WIDE = "SPREAD_TOO_WIDE"


class RiskInputError(ValueError):
    """Raised when inputs are structurally unusable (not a business rejection)."""


def D(value: object | None, default: Decimal | None = None) -> Decimal | None:
    """Convert to Decimal without inheriting float binary artefacts."""
    if value is None:
        return default
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise RiskInputError("boolean is not a valid number")
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise RiskInputError("non-finite number")
        return Decimal(repr(value))
    if isinstance(value, str):
        try:
            return Decimal(value)
        except InvalidOperation as exc:
            raise RiskInputError(f"invalid decimal: {value!r}") from exc
    raise RiskInputError(f"unsupported numeric type: {type(value).__name__}")


def _q(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_DOWN)


# -- configuration -----------------------------------------------------------


@dataclass(frozen=True)
class InstrumentSpec:
    """Contract specifications. ``None`` means "unknown", which is rejected.

    ``min_notional`` is expressed in the *account* currency (convert from the
    quote currency with ``quote_to_account_fx`` when constructing the spec) so
    the notional gate compares like with like.
    """

    symbol: str
    tick_size: Decimal
    quantity_precision: int
    contract_multiplier: Decimal = ONE
    lot_size: Decimal = Decimal("0.00000001")
    min_quantity: Decimal = ZERO
    max_quantity: Decimal | None = None
    min_notional: Decimal = ZERO
    max_leverage: Decimal = ONE
    margin_rate: Decimal = ONE
    maker_fee_bps: Decimal = ZERO
    taker_fee_bps: Decimal = Decimal("6")
    slippage_bps: Decimal = Decimal("2")

    def problems(self) -> list[str]:
        issues: list[str] = []
        if self.tick_size <= 0:
            issues.append("tick_size must be positive")
        if self.contract_multiplier <= 0:
            issues.append("contract_multiplier must be positive")
        if self.lot_size <= 0:
            issues.append("lot_size must be positive")
        if self.quantity_precision < 0:
            issues.append("quantity_precision must be >= 0")
        if self.margin_rate <= 0:
            issues.append("margin_rate must be positive")
        if self.max_leverage <= 0:
            issues.append("max_leverage must be positive")
        if self.slippage_bps < 0:
            issues.append("slippage_bps must be >= 0")
        return issues


@dataclass(frozen=True)
class AccountRiskConfig:
    """Per-account risk limits. Percentages are human percentages (0.5 = 0.5%)."""

    capital: Decimal
    currency: str = "INR"
    risk_per_trade_pct: Decimal = Decimal("0.5")
    daily_loss_limit_pct: Decimal = Decimal("2")
    weekly_loss_limit_pct: Decimal = Decimal("5")
    max_open_positions: int = 3
    max_portfolio_exposure_pct: Decimal = Decimal("100")
    max_consecutive_losses: int = 3
    min_rr: Decimal = Decimal("2")
    max_spread_bps: Decimal = Decimal("5")
    quote_to_account_fx: Decimal = ONE
    kill_switch: bool = False

    def problems(self) -> list[str]:
        issues: list[str] = []
        if self.capital <= 0:
            issues.append("capital must be positive")
        if self.risk_per_trade_pct <= 0:
            issues.append("risk_per_trade_pct must be positive")
        if self.quote_to_account_fx <= 0:
            issues.append("quote_to_account_fx must be positive")
        if self.max_open_positions < 0:
            issues.append("max_open_positions must be >= 0")
        return issues


@dataclass(frozen=True)
class AccountState:
    """Observed account state used by the loss and position gates."""

    open_positions: int = 0
    open_notional: Decimal = ZERO
    realised_pnl_today: Decimal = ZERO
    realised_pnl_week: Decimal = ZERO
    consecutive_losses: int = 0


@dataclass(frozen=True)
class MarketLevels:
    """Structure and volatility inputs for the stop/target engines."""

    swing_high: Decimal | None = None
    swing_low: Decimal | None = None
    atr: Decimal | None = None
    strategy_invalidation: Decimal | None = None
    support: Decimal | None = None
    resistance: Decimal | None = None


# -- results -----------------------------------------------------------------


@dataclass
class PositionSizing:
    position_size: Decimal
    risk_amount: Decimal
    risk_per_unit: Decimal
    notional: Decimal
    margin_required: Decimal
    estimated_fees: Decimal
    estimated_slippage: Decimal
    estimated_spread_cost: Decimal
    # ``max_loss`` includes fees, slippage and spread. ``price_risk`` is only
    # the distance to the stop (size × |entry − stop| × multiplier × fx).
    max_loss: Decimal
    price_risk: Decimal
    raw_size: Decimal
    rounded_size: Decimal


@dataclass
class TradePlan:
    symbol: str
    direction: str
    entry: Decimal | None
    stop: Decimal | None
    tp1: Decimal | None
    tp2: Decimal | None
    tp3: Decimal | None
    partials: list[dict]
    risk_amount: Decimal
    position_size: Decimal
    estimated_fees: Decimal
    estimated_slippage: Decimal
    estimated_spread_cost: Decimal
    max_loss: Decimal
    price_risk: Decimal
    potential_profit: Decimal
    rr: Decimal | None
    margin_required: Decimal
    notional: Decimal
    leverage_used: Decimal
    trailing: dict
    break_even: dict
    approved: bool
    violations: list[dict]
    notes: list[str] = field(default_factory=list)
    account_currency: str = "INR"

    def to_dict(self) -> dict:
        def num(value: Decimal | None) -> float | None:
            return None if value is None else float(value)

        return {
            "symbol": self.symbol,
            "direction": self.direction,
            "entry": num(self.entry),
            "stop_loss": num(self.stop),
            "tp1": num(self.tp1),
            "tp2": num(self.tp2),
            "tp3": num(self.tp3),
            "partials": [
                {
                    "label": item.get("label"),
                    "price": num(item.get("price"))
                    if isinstance(item.get("price"), Decimal)
                    else item.get("price"),
                    "size_pct": item.get("size_pct"),
                }
                for item in self.partials
            ],
            "risk_amount": num(self.risk_amount),
            "position_size": num(self.position_size),
            "estimated_fees": num(self.estimated_fees),
            "estimated_slippage": num(self.estimated_slippage),
            "estimated_spread_cost": num(self.estimated_spread_cost),
            "max_loss": num(self.max_loss),
            "price_risk": num(self.price_risk),
            "potential_profit": num(self.potential_profit),
            "risk_reward": num(self.rr),
            "margin_required": num(self.margin_required),
            "notional": num(self.notional),
            "leverage_used": num(self.leverage_used),
            "trailing": self.trailing,
            "break_even": self.break_even,
            "validation_status": "approved" if self.approved else "rejected",
            "approved": self.approved,
            "violations": self.violations,
            "notes": self.notes,
            "account_currency": self.account_currency,
        }


# -- engine ------------------------------------------------------------------


class RiskEngine:
    """Deterministic, spec-aware position sizing and trade validation."""

    def __init__(
        self,
        account: AccountRiskConfig,
        spec: InstrumentSpec,
        *,
        state: AccountState | None = None,
        levels: MarketLevels | None = None,
    ) -> None:
        self.account = account
        self.spec = spec
        self.state = state or AccountState()
        self.levels = levels or MarketLevels()

    # -- helpers -----------------------------------------------------------

    @property
    def equity(self) -> Decimal:
        return self.account.capital

    @property
    def risk_amount(self) -> Decimal:
        return self.equity * self.account.risk_per_trade_pct / PCT

    def _to_account(self, quote_amount: Decimal) -> Decimal:
        return quote_amount * self.account.quote_to_account_fx

    def _align_price(self, price: Decimal) -> Decimal:
        tick = self.spec.tick_size
        if tick <= 0:
            return price
        return (price / tick).to_integral_value(rounding=ROUND_HALF_UP) * tick

    def _on_tick(self, price: Decimal) -> bool:
        tick = self.spec.tick_size
        if tick <= 0:
            return False
        steps = price / tick
        return steps == steps.to_integral_value()

    def _round_quantity(self, quantity: Decimal) -> Decimal:
        """Round down to the lot size and the exchange quantity precision."""
        lot = self.spec.lot_size
        steps = (quantity / lot).to_integral_value(rounding=ROUND_DOWN)
        stepped = steps * lot
        return _q(stepped, self.spec.quantity_precision)

    def _cost_per_unit(
        self, entry: Decimal, stop: Decimal, spread_bps: Decimal
    ) -> tuple[Decimal, Decimal, Decimal, Decimal]:
        """Return (risk_per_unit, fee_per_unit, slippage_per_unit, spread_per_unit).

        All values are in the account currency per one unit of the base asset.
        """
        mult = self.spec.contract_multiplier
        fx = self.account.quote_to_account_fx
        stop_distance = abs(entry - stop)
        fee_bps = self.spec.taker_fee_bps
        # Fees are charged on entry and exit notional.
        fee = (entry + stop) * mult * fee_bps / BPS * fx
        # Slippage is modelled on both fills.
        slippage = (entry + stop) * mult * self.spec.slippage_bps / BPS * fx
        # Spread is paid once, round trip, at the entry price.
        spread = entry * mult * spread_bps / BPS * fx
        risk = stop_distance * mult * fx + fee + slippage + spread
        return risk, fee, slippage, spread

    def size_position(
        self,
        *,
        entry: Decimal,
        stop: Decimal,
        spread_bps: Decimal = ZERO,
    ) -> PositionSizing:
        risk_per_unit, fee_unit, slip_unit, spread_unit = self._cost_per_unit(
            entry, stop, spread_bps
        )
        if risk_per_unit <= 0:
            raise RiskInputError("risk per unit is not positive")
        raw = self.risk_amount / risk_per_unit
        size = self._round_quantity(raw)
        if self.spec.max_quantity is not None and size > self.spec.max_quantity:
            size = self._round_quantity(self.spec.max_quantity)
        notional = self._to_account(size * entry * self.spec.contract_multiplier)
        margin = notional * self.spec.margin_rate
        fees = size * fee_unit
        slippage = size * slip_unit
        spread_cost = size * spread_unit
        max_loss = size * risk_per_unit
        price_risk = self._to_account(
            size * abs(entry - stop) * self.spec.contract_multiplier
        )
        return PositionSizing(
            position_size=size,
            risk_amount=self.risk_amount,
            risk_per_unit=risk_per_unit,
            notional=notional,
            margin_required=margin,
            estimated_fees=fees,
            estimated_slippage=slippage,
            estimated_spread_cost=spread_cost,
            max_loss=max_loss,
            price_risk=price_risk,
            raw_size=raw,
            rounded_size=size,
        )

    def size_position_at(
        self,
        *,
        size: Decimal,
        entry: Decimal,
        stop: Decimal,
        spread_bps: Decimal = ZERO,
    ) -> PositionSizing:
        """Build the sizing record for an *explicit* quantity.

        Used to validate a user- or strategy-supplied size against the same
        cost model as automatic sizing; it never enlarges or shrinks the size.
        """
        quantity = D(size)
        if quantity is None or quantity <= 0:
            raise RiskInputError("size must be positive")
        risk_per_unit, fee_unit, slip_unit, spread_unit = self._cost_per_unit(
            entry, stop, spread_bps
        )
        quantity = self._round_quantity(quantity)
        if self.spec.max_quantity is not None and quantity > self.spec.max_quantity:
            quantity = self._round_quantity(self.spec.max_quantity)
        notional = self._to_account(
            quantity * entry * self.spec.contract_multiplier
        )
        margin = notional * self.spec.margin_rate
        price_risk = self._to_account(
            quantity * abs(entry - stop) * self.spec.contract_multiplier
        )
        return PositionSizing(
            position_size=quantity,
            risk_amount=self.risk_amount,
            risk_per_unit=risk_per_unit,
            notional=notional,
            margin_required=margin,
            estimated_fees=quantity * fee_unit,
            estimated_slippage=quantity * slip_unit,
            estimated_spread_cost=quantity * spread_unit,
            max_loss=quantity * risk_per_unit,
            price_risk=price_risk,
            raw_size=quantity,
            rounded_size=quantity,
        )

    # -- stop loss engine --------------------------------------------------

    def structure_stop(
        self,
        direction: str,
        *,
        entry: Decimal,
        buffer_atr: Decimal = Decimal("0.25"),
    ) -> Decimal | None:
        """Derive a stop from structure, never from a desired R:R.

        Long: the lowest of (swing low, strategy invalidation) minus an ATR
        buffer. Short: the highest of (swing high, strategy invalidation) plus an
        ATR buffer. Returns ``None`` when there is no structural reference.
        """
        lv = self.levels
        buffer = (lv.atr or ZERO) * buffer_atr
        if direction == "long":
            candidates = [
                value
                for value in (lv.swing_low, lv.strategy_invalidation, lv.support)
                if value is not None and value < entry
            ]
            if not candidates:
                return None
            return self._align_price(min(candidates) - buffer)
        candidates = [
            value
            for value in (lv.swing_high, lv.strategy_invalidation, lv.resistance)
            if value is not None and value > entry
        ]
        if not candidates:
            return None
        return self._align_price(max(candidates) + buffer)

    def atr_stop(
        self, direction: str, *, entry: Decimal, multiple: Decimal = Decimal("1.5")
    ) -> Decimal | None:
        if self.levels.atr is None or self.levels.atr <= 0:
            return None
        offset = self.levels.atr * multiple
        return self._align_price(entry - offset if direction == "long" else entry + offset)

    # -- take profit engine ------------------------------------------------

    def take_profits(
        self,
        direction: str,
        *,
        entry: Decimal,
        stop: Decimal,
        partial_splits: Sequence[Decimal] = (
            Decimal("0.5"),
            Decimal("0.3"),
            Decimal("0.2"),
        ),
    ) -> tuple[Decimal, Decimal, Decimal, list[dict]]:
        """Targets from actual market levels, falling back to R multiples.

        TP1 prefers the nearest structural level beyond entry; TP2 the next; TP3
        the furthest, or a 4R extension. The stop is never moved to manufacture a
        reward multiple — if the resulting R:R is too low the caller rejects.
        """
        risk = abs(entry - stop)
        sign = ONE if direction == "long" else -ONE
        lv = self.levels
        structural: list[Decimal] = []
        if direction == "long":
            for value in (lv.resistance, lv.swing_high):
                if value is not None and value > entry:
                    structural.append(value)
        else:
            for value in (lv.support, lv.swing_low):
                if value is not None and value < entry:
                    structural.append(value)
        structural = sorted(set(structural), key=lambda v: abs(v - entry))

        def beyond(level: Decimal, minimum_r: Decimal) -> bool:
            return abs(level - entry) >= risk * minimum_r

        tp1 = structural[0] if structural and beyond(structural[0], Decimal("1")) else None
        tp2 = None
        if len(structural) >= 2 and beyond(structural[1], Decimal("1.5")):
            tp2 = structural[1]
        tp3 = None
        if len(structural) >= 3 and beyond(structural[2], Decimal("2.5")):
            tp3 = structural[2]

        tp1 = tp1 if tp1 is not None else entry + sign * risk * Decimal("1.5")
        tp2 = tp2 if tp2 is not None else entry + sign * risk * Decimal("2.5")
        tp3 = tp3 if tp3 is not None else entry + sign * risk * Decimal("4.0")
        # Enforce monotonic targets.
        tp2 = max(tp2, tp1 + sign * risk * Decimal("0.5"), key=lambda v: (v - entry) * sign)
        tp3 = max(tp3, tp2 + sign * risk * Decimal("0.5"), key=lambda v: (v - entry) * sign)

        splits = list(partial_splits)
        partials = [
            {"label": f"TP{index + 1}", "price": self._align_price(price), "size_pct": int(split * 100)}
            for index, (price, split) in enumerate(zip((tp1, tp2, tp3), splits))
        ]
        return (
            self._align_price(tp1),
            self._align_price(tp2),
            self._align_price(tp3),
            partials,
        )

    @staticmethod
    def break_even(entry: Decimal, direction: str, trigger_r: Decimal = ONE) -> dict:
        return {
            "trigger_r": float(trigger_r),
            "stop": float(entry),
            "rule": (
                f"Move stop to break-even after {float(trigger_r):g}R is reached"
            ),
        }

    @staticmethod
    def trailing(
        direction: str,
        atr: Decimal | None,
        multiple: Decimal = Decimal("1"),
    ) -> dict:
        if atr is None or atr <= 0:
            return {"enabled": False, "reason": "ATR unavailable"}
        return {
            "enabled": True,
            "distance": float(atr * multiple),
            "rule": (
                f"Trail stop {float(multiple):g}×ATR behind the best price"
            ),
        }

    # -- validation --------------------------------------------------------

    def _gate_violations(
        self,
        *,
        entry: Decimal,
        stop: Decimal | None,
        rr: Decimal | None,
        spread_bps: Decimal,
        data_age_seconds: Decimal | None,
        max_data_age_seconds: Decimal,
        sizing: PositionSizing | None,
        risk_basis: str = "costs",
    ) -> list[dict]:
        violations: list[dict] = []

        def fail(code: str, detail: str) -> None:
            violations.append({"code": code, "detail": detail})

        if self.account.kill_switch:
            fail(KILL_SWITCH, "The account kill switch is engaged.")
        if self.spec.problems():
            fail(MISSING_CONTRACT_INFO, "; ".join(self.spec.problems()))

        if stop is None:
            fail(STOP_MISSING, "No stop loss could be derived from structure.")
        else:
            if stop <= 0 or entry <= 0:
                fail(INVALID_PRICE, "Entry and stop must be positive.")
            if not self._on_tick(entry):
                fail(
                    PRICE_NOT_ON_TICK,
                    f"Entry {entry} is not a multiple of tick {self.spec.tick_size}.",
                )
            if not self._on_tick(stop):
                fail(
                    PRICE_NOT_ON_TICK,
                    f"Stop {stop} is not a multiple of tick {self.spec.tick_size}.",
                )

        if data_age_seconds is not None and data_age_seconds > max_data_age_seconds:
            fail(
                STALE_DATA,
                f"Market data is {data_age_seconds:.0f}s old; limit {max_data_age_seconds:.0f}s.",
            )
        if spread_bps > self.account.max_spread_bps:
            fail(
                SPREAD_TOO_WIDE,
                f"Spread {spread_bps} bps exceeds {self.account.max_spread_bps} bps.",
            )

        if rr is None or rr < self.account.min_rr:
            fail(
                RR_BELOW_MIN,
                f"Reward {rr if rr is not None else 'unknown'} is below the "
                f"{self.account.min_rr} minimum.",
            )

        if sizing is not None:
            if sizing.position_size <= 0:
                fail(MIN_LOT_VIOLATION, "Sized quantity is zero after lot rounding.")
            elif sizing.position_size < self.spec.min_quantity:
                fail(
                    MIN_LOT_VIOLATION,
                    f"Size {sizing.position_size} is below the minimum "
                    f"{self.spec.min_quantity}.",
                )
            if sizing.notional < self.spec.min_notional:
                fail(
                    MIN_NOTIONAL_VIOLATION,
                    f"Notional {sizing.notional} is below the minimum "
                    f"{self.spec.min_notional}.",
                )
            basis_risk = (
                sizing.price_risk if risk_basis == "price" else sizing.max_loss
            )
            if basis_risk > self.risk_amount + self._epsilon():
                fail(
                    POSITION_SIZE_EXCEEDS_RISK,
                    f"Risk {basis_risk} exceeds the allowed risk "
                    f"{self.risk_amount}.",
                )
            if sizing.margin_required > self.equity:
                fail(
                    INSUFFICIENT_MARGIN,
                    f"Margin {sizing.margin_required} exceeds equity {self.equity}.",
                )
            if self.spec.max_leverage > 0:
                leverage = (
                    sizing.notional / self.equity if self.equity > 0 else ZERO
                )
                if leverage > self.spec.max_leverage:
                    fail(
                        PORTFOLIO_EXPOSURE,
                        f"Leverage {leverage:.2f}× exceeds the {self.spec.max_leverage}× cap.",
                    )
            exposure_cap = (
                self.equity * self.account.max_portfolio_exposure_pct / PCT
            )
            if self.state.open_notional + sizing.notional > exposure_cap:
                fail(
                    PORTFOLIO_EXPOSURE,
                    f"Total exposure would be "
                    f"{self.state.open_notional + sizing.notional}, above the "
                    f"{exposure_cap} cap.",
                )

        if self.state.open_positions >= self.account.max_open_positions:
            fail(
                MAX_POSITIONS,
                f"Already holding {self.state.open_positions} of "
                f"{self.account.max_open_positions} positions.",
            )
        if self.state.consecutive_losses >= self.account.max_consecutive_losses:
            fail(
                MAX_CONSECUTIVE_LOSSES,
                f"{self.state.consecutive_losses} consecutive losses reached the "
                f"{self.account.max_consecutive_losses} limit.",
            )

        daily_limit = self.equity * self.account.daily_loss_limit_pct / PCT
        if self.state.realised_pnl_today <= -daily_limit:
            fail(
                DAILY_LOSS_LIMIT,
                f"Daily loss {-self.state.realised_pnl_today} reached the "
                f"{daily_limit} limit.",
            )
        weekly_limit = self.equity * self.account.weekly_loss_limit_pct / PCT
        if self.state.realised_pnl_week <= -weekly_limit:
            fail(
                WEEKLY_LOSS_LIMIT,
                f"Weekly loss {-self.state.realised_pnl_week} reached the "
                f"{weekly_limit} limit.",
            )
        return violations

    def _epsilon(self) -> Decimal:
        return max(self.equity * Decimal("0.000001"), Decimal("0.01"))

    # -- full evaluation ---------------------------------------------------

    def _override_targets(
        self, direction: str, entry: Decimal, targets: Sequence[object]
    ) -> tuple[Decimal, Decimal, Decimal, list[dict]]:
        """Use caller-supplied targets (aligned to tick), never re-derive them."""
        if len(targets) != 3:
            raise RiskInputError("exactly three take-profit targets are required")
        aligned: list[Decimal] = []
        for target in targets:
            value = D(target)
            if value is None or value <= 0:
                raise RiskInputError("take-profit targets must be positive")
            aligned.append(self._align_price(value))
        splits = (Decimal("0.5"), Decimal("0.3"), Decimal("0.2"))
        partials = [
            {"label": f"TP{index + 1}", "price": price, "size_pct": int(split * 100)}
            for index, (price, split) in enumerate(zip(aligned, splits))
        ]
        return aligned[0], aligned[1], aligned[2], partials

    def evaluate(
        self,
        *,
        direction: str,
        entry: Decimal,
        stop: Decimal | None = None,
        size: Decimal | None = None,
        take_profits: Sequence[object] | None = None,
        spread_bps: Decimal = ZERO,
        data_age_seconds: Decimal | None = None,
        max_data_age_seconds: Decimal = Decimal("60"),
        use_structure_stop: bool = True,
        risk_basis: str = "costs",
    ) -> TradePlan:
        """Produce a complete, validated trade plan (or a rejection).

        ``size`` validates an explicit quantity instead of auto-sizing.
        ``take_profits`` overrides the target engine with caller-supplied levels.
        ``risk_basis`` selects whether the per-trade risk gate compares the
        cost-inclusive ``max_loss`` (default) or only the ``price_risk``.
        """
        notes: list[str] = []
        if direction not in ("long", "short"):
            raise RiskInputError("direction must be 'long' or 'short'")
        if risk_basis not in ("costs", "price"):
            raise RiskInputError("risk_basis must be 'costs' or 'price'")
        entry = D(entry)  # type: ignore[assignment]
        if entry is None or entry <= 0:
            raise RiskInputError("entry must be positive")

        resolved_stop = D(stop)
        if resolved_stop is None and use_structure_stop:
            resolved_stop = self.structure_stop(direction, entry=entry)
            if resolved_stop is not None:
                notes.append("Stop derived from market structure with an ATR buffer.")

        violations: list[dict] = []
        if resolved_stop is not None:
            if direction == "long" and resolved_stop >= entry:
                violations.append(
                    {
                        "code": STOP_WRONG_SIDE,
                        "detail": "A long stop must be below the entry.",
                    }
                )
            if direction == "short" and resolved_stop <= entry:
                violations.append(
                    {
                        "code": STOP_WRONG_SIDE,
                        "detail": "A short stop must be above the entry.",
                    }
                )
            resolved_stop = self._align_price(resolved_stop)

        sizing: PositionSizing | None = None
        tp1 = tp2 = tp3 = None
        partials: list[dict] = []
        rr: Decimal | None = None
        potential_profit = ZERO
        if resolved_stop is not None and not violations:
            if size is not None:
                sizing = self.size_position_at(
                    size=size, entry=entry, stop=resolved_stop, spread_bps=spread_bps
                )
            else:
                sizing = self.size_position(
                    entry=entry, stop=resolved_stop, spread_bps=spread_bps
                )
            if take_profits is not None:
                tp1, tp2, tp3, partials = self._override_targets(
                    direction, entry, take_profits
                )
            else:
                tp1, tp2, tp3, partials = self.take_profits(
                    direction, entry=entry, stop=resolved_stop
                )
            risk = abs(entry - resolved_stop)
            if risk > 0:
                rr = abs(tp2 - entry) / risk
            potential_profit = (
                abs(tp2 - entry)
                * sizing.position_size
                * self.spec.contract_multiplier
                * self.account.quote_to_account_fx
            )

        gate_violations = self._gate_violations(
            entry=entry,
            stop=resolved_stop,
            rr=rr,
            spread_bps=spread_bps,
            data_age_seconds=data_age_seconds,
            max_data_age_seconds=max_data_age_seconds,
            sizing=sizing,
            risk_basis=risk_basis,
        )
        # De-duplicate while preserving order.
        seen: set[str] = set()
        for violation in violations + gate_violations:
            if violation["code"] in seen:
                continue
            seen.add(violation["code"])
            violations.append(violation)

        notional = sizing.notional if sizing else ZERO
        margin = sizing.margin_required if sizing else ZERO
        leverage_used = (
            notional / self.equity if self.equity > 0 and notional > 0 else ZERO
        )

        return TradePlan(
            symbol=self.spec.symbol,
            direction=direction,
            entry=entry,
            stop=resolved_stop,
            tp1=tp1,
            tp2=tp2,
            tp3=tp3,
            partials=partials,
            risk_amount=self.risk_amount,
            position_size=sizing.position_size if sizing else ZERO,
            estimated_fees=sizing.estimated_fees if sizing else ZERO,
            estimated_slippage=sizing.estimated_slippage if sizing else ZERO,
            estimated_spread_cost=sizing.estimated_spread_cost if sizing else ZERO,
            max_loss=sizing.max_loss if sizing else ZERO,
            price_risk=sizing.price_risk if sizing else ZERO,
            potential_profit=potential_profit,
            rr=rr,
            margin_required=margin,
            notional=notional,
            leverage_used=leverage_used,
            trailing=self.trailing(direction, self.levels.atr),
            break_even=self.break_even(entry, direction),
            approved=not violations,
            violations=violations,
            notes=notes,
            account_currency=self.account.currency,
        )


def summarise(violations: Iterable[dict]) -> str:
    return "; ".join(f"{item['code']}: {item['detail']}" for item in violations)


__all__ = [
    "D",
    "AccountRiskConfig",
    "AccountState",
    "InstrumentSpec",
    "MarketLevels",
    "PositionSizing",
    "RiskEngine",
    "RiskInputError",
    "TradePlan",
    "summarise",
]
