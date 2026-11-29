"""Market-data persistence: raw candles, provider health, cache, quality events.

These tables predate the Phase 3 domain model and are kept intact. The only
Phase 3 change is an optional ``instrument_id`` foreign key on
``market_candles`` so candles can be joined to the instrument catalogue.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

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
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, JSONType


class MarketCandle(Base):
    __tablename__ = "market_candles"
    __table_args__ = (
        UniqueConstraint(
            "provider",
            "symbol",
            "timeframe_seconds",
            "open_time",
            name="uq_market_candle",
        ),
        Index(
            "ix_market_candles_lookup",
            "symbol",
            "timeframe_seconds",
            "open_time",
        ),
        Index("ix_market_candles_provider_time", "provider", "open_time"),
        Index("ix_market_candles_instrument_time", "instrument_id", "open_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    instrument_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("instruments.id", ondelete="SET NULL"), nullable=True
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    timeframe_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    open: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    high: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    low: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    close: Mapped[Decimal] = mapped_column(Numeric(24, 10), nullable=False)
    volume: Mapped[Decimal] = mapped_column(Numeric(30, 10), nullable=False)
    is_final: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class CacheEntry(Base):
    __tablename__ = "cache_entries"

    key: Mapped[str] = mapped_column(String(255), primary_key=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ProviderHealth(Base):
    __tablename__ = "provider_health"
    __table_args__ = (
        Index("ix_provider_health_provider_time", "provider", "checked_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DataQualityEvent(Base):
    __tablename__ = "data_quality_events"
    __table_args__ = (Index("ix_data_quality_created", "created_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    timeframe_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class MarketReference(Base):
    """Aggregator reference metadata (CoinGecko).

    This is discovery/context data only. Its prices are aggregated and always
    tagged ``delayed``; it is never used as a tradable quote.
    """

    __tablename__ = "market_reference"
    __table_args__ = (
        UniqueConstraint("coingecko_id", name="uq_market_reference_coin"),
        Index("ix_market_reference_symbol", "symbol"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    coingecko_id: Mapped[str] = mapped_column(String(80), nullable=False)
    symbol: Mapped[str] = mapped_column(String(32), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    price_usd: Mapped[Decimal | None] = mapped_column(Numeric(24, 10), nullable=True)
    market_cap_usd: Mapped[Decimal | None] = mapped_column(Numeric(30, 2), nullable=True)
    market_cap_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    change_24h_pct: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    volume_24h_usd: Mapped[Decimal | None] = mapped_column(Numeric(30, 2), nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    data_status: Mapped[str] = mapped_column(String(16), nullable=False, default="delayed")
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
