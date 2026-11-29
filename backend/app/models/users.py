"""Identity, sessions and per-account configuration."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (Index("ix_users_email_lower", "email"),)

    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    account: Mapped["AccountSettings"] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="selectin",
    )


class AuthSession(Base, UUIDPrimaryKeyMixin):
    """A server-side session record so tokens can be revoked on logout.

    The JWT carries the ``jti``; a token is only accepted while a matching,
    unrevoked, unexpired row exists. This gives real logout semantics without
    keeping a stateful cookie store.
    """

    __tablename__ = "auth_sessions"
    __table_args__ = (
        Index("ix_auth_sessions_user_active", "user_id", "revoked_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    jti: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)


class AccountSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Capital plus the deterministic risk limits the engine enforces.

    Balances are stored as *minor units* (paise/cents) in BIGINT to avoid
    floating-point drift. Percentages are basis points (1 bps = 0.01%).
    """

    __tablename__ = "account_settings"
    __table_args__ = (Index("ix_account_settings_user", "user_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )

    base_currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    display_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="INR"
    )
    timezone: Mapped[str] = mapped_column(
        String(64), nullable=False, default="Asia/Kolkata"
    )

    capital_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=5_000_000
    )
    risk_per_trade_bps: Mapped[int] = mapped_column(
        Integer, nullable=False, default=50
    )
    daily_loss_limit_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=100_000
    )
    weekly_loss_limit_minor: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=250_000
    )
    max_positions: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    max_symbol_positions: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    max_leverage_bps: Mapped[int] = mapped_column(
        Integer, nullable=False, default=10_000
    )
    max_portfolio_exposure_pct: Mapped[float] = mapped_column(
        Float, nullable=False, default=100.0
    )
    max_consecutive_losses: Mapped[int] = mapped_column(
        Integer, nullable=False, default=3
    )
    min_rr: Mapped[float] = mapped_column(Float, nullable=False, default=1.2)
    max_spread_bps: Mapped[float] = mapped_column(
        Float, nullable=False, default=5.0
    )
    min_net_edge_bps: Mapped[float] = mapped_column(
        Float, nullable=False, default=20.0
    )
    min_score: Mapped[int] = mapped_column(Integer, nullable=False, default=65)
    kill_switch: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    user: Mapped[User] = relationship(back_populates="account")
