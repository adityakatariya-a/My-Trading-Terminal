"""Paper trading, journal and computed performance metrics."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class PaperTrade(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A simulated position. Never connected to a real exchange order."""

    __tablename__ = "paper_trades"
    __table_args__ = (
        Index("ix_paper_trades_user_status", "user_id", "status"),
        Index("ix_paper_trades_user_opened", "user_id", "opened_at"),
        CheckConstraint("direction IN ('long','short')", name="direction_valid"),
        CheckConstraint("status IN ('open','closed')", name="status_valid"),
        CheckConstraint("size > 0", name="size_positive"),
        CheckConstraint("entry_price > 0", name="entry_positive"),
        CheckConstraint(
            "exit_reason IS NULL OR exit_reason IN "
            "('take_profit','stop_loss','manual','expired')",
            name="exit_reason_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    signal_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("trade_signals.id", ondelete="SET NULL"), nullable=True
    )
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("strategies.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    direction: Mapped[str] = mapped_column(String(8), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(8), nullable=False)
    entry_price: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    exit_price: Mapped[Decimal | None] = mapped_column(
        Numeric(24, 10), nullable=True
    )
    stop: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_1: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_2: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    take_profit_3: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    size: Mapped[Decimal] = mapped_column(Numeric(30, 10), nullable=False)
    risk_minor: Mapped[int] = mapped_column(Numeric(20, 0), nullable=False)
    fees_minor: Mapped[int] = mapped_column(
        Numeric(20, 0), nullable=False, default=0
    )
    realised_pnl_minor: Mapped[int | None] = mapped_column(
        Numeric(20, 0), nullable=True
    )
    r_multiple: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(8), nullable=False, default="open")
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    closed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    exit_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    journal: Mapped["JournalEntry | None"] = relationship(
        back_populates="trade", cascade="all, delete-orphan", uselist=False
    )


class JournalEntry(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "journal_entries"
    __table_args__ = (
        UniqueConstraint("trade_id", name="uq_journal_entries_trade"),
        CheckConstraint(
            "rule_adherence BETWEEN 1 AND 5", name="rule_adherence_range"
        ),
        CheckConstraint(
            "emotion IN ('calm','confident','anxious','frustrated','neutral')",
            name="emotion_valid",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    trade_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("paper_trades.id", ondelete="CASCADE"), nullable=False
    )
    notes: Mapped[str] = mapped_column(String(4000), nullable=False)
    emotion: Mapped[str] = mapped_column(String(16), nullable=False, default="neutral")
    rule_adherence: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    mistakes: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    tags: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)
    screenshots: Mapped[list] = mapped_column(JSONType, nullable=False, default=list)

    trade: Mapped[PaperTrade] = relationship(back_populates="journal")


class PerformanceMetric(Base, UUIDPrimaryKeyMixin):
    """A snapshot of computed analytics for a user and period.

    Analytics are always recomputed from trades; this table stores the latest
    computed snapshot so the UI can read it without recalculating on every poll.
    """

    __tablename__ = "performance_metrics"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "period", "as_of", name="uq_performance_metrics_window"
        ),
        Index("ix_performance_metrics_user_period", "user_id", "period", "as_of"),
        CheckConstraint(
            "period IN ('all','day','week','month')", name="period_valid"
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    period: Mapped[str] = mapped_column(String(8), nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    trades: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wins: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    losses: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    win_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    gross_profit_minor: Mapped[int] = mapped_column(
        Numeric(20, 0), nullable=False, default=0
    )
    gross_loss_minor: Mapped[int] = mapped_column(
        Numeric(20, 0), nullable=False, default=0
    )
    net_pnl_minor: Mapped[int] = mapped_column(
        Numeric(20, 0), nullable=False, default=0
    )
    profit_factor: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    expectancy_r: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    max_drawdown_minor: Mapped[int] = mapped_column(
        Numeric(20, 0), nullable=False, default=0
    )
    avg_win_r: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    avg_loss_r: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    payload: Mapped[dict] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
