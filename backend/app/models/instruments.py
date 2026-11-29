"""Instrument catalogue, point-in-time snapshots and watchlists."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin


class Instrument(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """A tradable pair, independent of any single provider."""

    __tablename__ = "instruments"
    __table_args__ = (
        Index("ix_instruments_symbol", "symbol"),
        Index("ix_instruments_active_quote", "is_active", "quote_asset"),
    )

    symbol: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    base_asset: Mapped[str] = mapped_column(String(16), nullable=False)
    quote_asset: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    instrument_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="spot"
    )
    primary_exchange: Mapped[str] = mapped_column(
        String(32), nullable=False, default="coinbase"
    )
    tick_size: Mapped[Decimal] = mapped_column(
        Numeric(24, 10), nullable=False, default=Decimal("0.0000000001")
    )
    price_precision: Mapped[int] = mapped_column(Integer, nullable=False, default=8)
    quantity_precision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=8
    )
    min_notional: Mapped[Decimal] = mapped_column(
        Numeric(24, 10), nullable=False, default=Decimal("1")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class MarketSnapshot(Base, UUIDPrimaryKeyMixin):
    """A stored best bid/ask observation, tagged with its data provenance."""

    __tablename__ = "market_snapshots"
    __table_args__ = (
        Index("ix_market_snapshots_instrument_time", "instrument_id", "fetched_at"),
        Index("ix_market_snapshots_symbol_time", "symbol", "fetched_at"),
    )

    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    data_status: Mapped[str] = mapped_column(String(16), nullable=False)
    bid: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    ask: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    last: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    volume_24h: Mapped[Decimal | None] = mapped_column(
        Numeric(30, 10), nullable=True
    )
    spread: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    spread_bps: Mapped[Decimal] = mapped_column(Numeric(12, 4), nullable=False)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Watchlist(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "watchlists"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_watchlists_user_name"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    items: Mapped[list["WatchlistItem"]] = relationship(
        back_populates="watchlist",
        cascade="all, delete-orphan",
        order_by="WatchlistItem.sort_order",
        lazy="selectin",
    )


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"
    __table_args__ = (
        UniqueConstraint(
            "watchlist_id", "instrument_id", name="uq_watchlist_items_pair"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    watchlist_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False
    )
    instrument_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("instruments.id", ondelete="CASCADE"), nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    watchlist: Mapped[Watchlist] = relationship(back_populates="items")
    instrument: Mapped[Instrument] = relationship(lazy="selectin")
