"""Paper trading and journal. Never touches a real exchange order."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import desc, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.analysis.risk_engine import MarketLevels, RiskEngine, summarise
from app.config import Settings
from app.errors import Conflict, InvalidRequest, NotFound, RiskLimitExceeded
from app.models import JournalEntry, PaperTrade, TradeSignal
from app.schemas import (
    JournalCreate,
    PaperTradeClose,
    PaperTradeCreate,
    PaperTradeUpdate,
)
from app.services.risk_inputs import (
    account_config,
    account_state,
    instrument_spec,
    quote_to_account_fx,
    require_account,
)
from app.timeutils import utcnow


def _to_minor(value_usd: float, fx: float) -> int:
    return int(round(value_usd * fx * 100))


class PaperService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def open(self, user_id: uuid.UUID, payload: PaperTradeCreate) -> PaperTrade:
        async with self._session_factory() as session:
            levels = await self._resolve_levels(session, user_id, payload)
            account = await require_account(session, self._settings, user_id)
            quote_fx = quote_to_account_fx(
                self._settings, levels["symbol"], account.base_currency
            )
            spec = await instrument_spec(
                session, levels["symbol"], account, quote_fx, self._settings
            )
            config = account_config(self._settings, account, quote_fx)
            state = await account_state(session, user_id, quote_fx)

            # The risk engine is the final authority: nothing below this line
            # may open a trade that it has not approved.
            engine = RiskEngine(config, spec, state=state, levels=MarketLevels())
            explicit_size = levels["size"]
            plan = engine.evaluate(
                direction=levels["direction"],
                entry=Decimal(str(levels["entry"])),
                stop=Decimal(str(levels["stop"])),
                size=(
                    Decimal(str(explicit_size))
                    if explicit_size is not None
                    else None
                ),
                take_profits=(
                    levels["take_profit_1"],
                    levels["take_profit_2"],
                    levels["take_profit_3"],
                ),
                spread_bps=Decimal("0"),
                use_structure_stop=False,
                risk_basis="price",
            )
            if not plan.approved:
                raise RiskLimitExceeded(
                    "The trade violates the configured risk limits.",
                    details={
                        "violations": plan.violations,
                        "summary": summarise(plan.violations),
                    },
                )

            risk_minor = int(round(plan.price_risk * 100))
            fees_minor = int(round(plan.estimated_fees * 100))

            trade = PaperTrade(
                user_id=user_id,
                instrument_id=levels["instrument_id"],
                signal_id=levels["signal_id"],
                strategy_id=levels["strategy_id"],
                symbol=levels["symbol"],
                direction=levels["direction"],
                timeframe=levels["timeframe"],
                entry_price=plan.entry,
                stop=plan.stop,
                take_profit_1=plan.tp1,
                take_profit_2=plan.tp2,
                take_profit_3=plan.tp3,
                size=plan.position_size,
                risk_minor=risk_minor,
                fees_minor=fees_minor,
                status="open",
                opened_at=utcnow(),
                notes=payload.notes,
            )
            session.add(trade)
            await session.commit()
            return trade

    async def update(
        self, user_id: uuid.UUID, trade_id: uuid.UUID, payload: PaperTradeUpdate
    ) -> PaperTrade:
        async with self._session_factory() as session:
            trade = await self._require_open(session, user_id, trade_id)
            if payload.stop is not None:
                if trade.direction == "long" and payload.stop >= float(trade.entry_price):
                    raise InvalidRequest("A long stop must be below the entry.")
                if trade.direction == "short" and payload.stop <= float(trade.entry_price):
                    raise InvalidRequest("A short stop must be above the entry.")
                trade.stop = Decimal(str(payload.stop))
            for field in ("take_profit_1", "take_profit_2", "take_profit_3"):
                value = getattr(payload, field)
                if value is not None:
                    setattr(trade, field, Decimal(str(value)))
            if payload.notes is not None:
                trade.notes = payload.notes
            await session.commit()
            return trade

    async def close(
        self, user_id: uuid.UUID, trade_id: uuid.UUID, payload: PaperTradeClose
    ) -> PaperTrade:
        async with self._session_factory() as session:
            trade = await self._require_open(session, user_id, trade_id)
            fx = self._settings.fx_usd_inr
            sign = 1 if trade.direction == "long" else -1
            pnl_usd = (
                (payload.exit_price - float(trade.entry_price)) * float(trade.size) * sign
            )
            gross_minor = _to_minor(pnl_usd, fx)
            exit_notional = _to_minor(float(trade.size) * payload.exit_price, fx)
            exit_fee = int(
                round(exit_notional * self._settings.taker_fee_bps / 10_000)
            )
            fees = payload.fees_minor if payload.fees_minor else int(trade.fees_minor) + exit_fee
            realised = gross_minor - fees
            risk_minor = int(trade.risk_minor)

            trade.exit_price = Decimal(str(payload.exit_price))
            trade.fees_minor = fees
            trade.realised_pnl_minor = realised
            trade.r_multiple = round(gross_minor / risk_minor, 4) if risk_minor else None
            trade.status = "closed"
            trade.closed_at = utcnow()
            trade.exit_reason = payload.exit_reason
            await session.commit()
            return trade

    async def list(
        self,
        user_id: uuid.UUID,
        *,
        status: str | None = None,
        limit: int = 100,
    ) -> list[PaperTrade]:
        async with self._session_factory() as session:
            stmt = (
                select(PaperTrade)
                .where(PaperTrade.user_id == user_id)
                .order_by(desc(PaperTrade.opened_at))
                .limit(limit)
            )
            if status:
                stmt = stmt.where(PaperTrade.status == status)
            return list((await session.scalars(stmt)).all())

    async def get(self, user_id: uuid.UUID, trade_id: uuid.UUID) -> PaperTrade:
        async with self._session_factory() as session:
            trade = await session.scalar(
                select(PaperTrade).where(
                    PaperTrade.id == trade_id, PaperTrade.user_id == user_id
                )
            )
            if trade is None:
                raise NotFound("Paper trade not found.")
            return trade

    async def add_journal(
        self, user_id: uuid.UUID, payload: JournalCreate
    ) -> JournalEntry:
        async with self._session_factory() as session:
            trade = await session.scalar(
                select(PaperTrade).where(
                    PaperTrade.id == payload.trade_id, PaperTrade.user_id == user_id
                )
            )
            if trade is None:
                raise NotFound("Paper trade not found.")
            entry = JournalEntry(
                user_id=user_id,
                trade_id=payload.trade_id,
                notes=payload.notes,
                emotion=payload.emotion,
                rule_adherence=payload.rule_adherence,
                mistakes=payload.mistakes,
                tags=payload.tags,
                screenshots=payload.screenshots,
            )
            session.add(entry)
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                raise Conflict("This trade already has a journal entry.") from exc
            return entry

    async def journal(self, user_id: uuid.UUID, limit: int = 100) -> list[JournalEntry]:
        async with self._session_factory() as session:
            return list(
                (
                    await session.scalars(
                        select(JournalEntry)
                        .where(JournalEntry.user_id == user_id)
                        .order_by(desc(JournalEntry.created_at))
                        .limit(limit)
                    )
                ).all()
            )

    async def _resolve_levels(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        payload: PaperTradeCreate,
    ) -> dict:
        if payload.signal_id is not None:
            signal = await session.scalar(
                select(TradeSignal).where(
                    TradeSignal.id == payload.signal_id,
                    TradeSignal.user_id == user_id,
                )
            )
            if signal is None:
                raise NotFound("Signal not found.")
            return {
                "instrument_id": signal.instrument_id,
                "signal_id": signal.id,
                "strategy_id": signal.strategy_id,
                "symbol": signal.symbol,
                "direction": signal.direction,
                "timeframe": signal.timeframe,
                "entry": float(signal.entry),
                "stop": float(signal.stop),
                "take_profit_1": float(signal.take_profit_1),
                "take_profit_2": float(signal.take_profit_2),
                "take_profit_3": float(signal.take_profit_3),
                "size": payload.size,
            }

        assert payload.symbol and payload.direction and payload.timeframe
        entry = float(payload.entry)
        stop = float(payload.stop)
        if payload.direction == "long" and stop >= entry:
            raise InvalidRequest("A long stop must be below the entry.")
        if payload.direction == "short" and stop <= entry:
            raise InvalidRequest("A short stop must be above the entry.")
        return {
            "instrument_id": None,
            "signal_id": None,
            "strategy_id": None,
            "symbol": payload.symbol.upper(),
            "direction": payload.direction,
            "timeframe": payload.timeframe,
            "entry": entry,
            "stop": stop,
            "take_profit_1": float(payload.take_profit_1),
            "take_profit_2": float(payload.take_profit_2),
            "take_profit_3": float(payload.take_profit_3),
            "size": payload.size,
        }

    async def _require_open(
        self, session: AsyncSession, user_id: uuid.UUID, trade_id: uuid.UUID
    ) -> PaperTrade:
        trade = await session.scalar(
            select(PaperTrade).where(
                PaperTrade.id == trade_id, PaperTrade.user_id == user_id
            )
        )
        if trade is None:
            raise NotFound("Paper trade not found.")
        if trade.status != "open":
            raise Conflict("This trade is already closed.")
        return trade
