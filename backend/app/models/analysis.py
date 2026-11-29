"""Strategies, analysis runs, trade signals and risk assessments."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class Strategy(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "strategies"

    key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(String(500), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    timeframes: Mapped[list[str]] = mapped_column(JSONType, nullable=False)
    min_score: Mapped[int] = mapped_column(Integer, nullable=False, default=65)
    params: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)


class AnalysisResult(Base, UUIDPrimaryKeyMixin):
    """A frozen, reproducible record of one analysis run.

    ``data_snapshot_hash`` plus ``engine_version``/``indicator_set_version`` make
    the result auditable: the same inputs must reproduce the same decision.
    """

    __tablename__ = "analysis_results"
    __table_args__ = (
        Index("ix_analysis_results_user_created", "user_id", "created_at"),
        Index("ix_analysis_results_symbol_time", "symbol", "as_of"),
        CheckConstraint(
            "decision IN ('long_setup','short_setup','no_trade')",
            name="decision_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("strategies.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    reference_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    indicators: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    structure: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    levels: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    setup: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    no_trade_reasons: Mapped[list] = mapped_column(
        JSONType, nullable=False, default=list
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    data_status: Mapped[str] = mapped_column(String(16), nullable=False)
    data_snapshot_hash: Mapped[str] = mapped_column(String(80), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(16), nullable=False)
    indicator_set_version: Mapped[str] = mapped_column(
        String(16), nullable=False
    )
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    signals: Mapped[list["TradeSignal"]] = relationship(
        back_populates="analysis", cascade="all, delete-orphan"
    )


class TradeSignal(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "trade_signals"
    __table_args__ = (
        Index("ix_trade_signals_user_status", "user_id", "status"),
        Index("ix_trade_signals_symbol_created", "symbol", "created_at"),
        CheckConstraint("direction IN ('long','short')", name="direction_valid"),
        CheckConstraint(
            "status IN ('active','executed','expired','invalidated')",
            name="status_valid",
        ),
        CheckConstraint("stop > 0 AND entry > 0", name="prices_positive"),
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint("score BETWEEN 0 AND 100", name="score_range"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    analysis_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_results.id", ondelete="SET NULL"), nullable=True
    )
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("strategies.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    exchange: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    entry: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    stop: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_1: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_2: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_3: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    size: Mapped[Decimal] = mapped_column(Numeric(30, 10), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    net_edge_bps: Mapped[float] = mapped_column(Float, nullable=False)
    cost_bps: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    invalidation: Mapped[str] = mapped_column(String(255), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    analysis: Mapped[AnalysisResult | None] = relationship(back_populates="signals")


class RiskAssessment(Base, UUIDPrimaryKeyMixin):
    """Deterministic sizing decision. The LLM never writes these values."""

    __tablename__ = "risk_assessments"
    __table_args__ = (
        Index("ix_risk_assessments_user_created", "user_id", "created_at"),
        Index("ix_risk_assessments_signal", "signal_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    signal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trade_signals.id", ondelete="SET NULL"), nullable=True
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    capital_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    risk_per_trade_bps: Mapped[int] = mapped_column(Integer, nullable=False)
    risk_amount_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    entry: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    stop: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    size: Mapped[Decimal] = mapped_column(Numeric(30, 10), nullable=False)
    notional_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    fees_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    total_risk_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    approved: Mapped[bool] = mapped_column(Boolean, nullable=False)
    violations: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
