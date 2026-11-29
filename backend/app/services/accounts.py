"""Account capital and deterministic risk configuration."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.errors import NotFound
from app.models import AccountSettings
from app.schemas import AccountSettingsUpdate, CapitalUpdate
from app.timeutils import utcnow


class AccountService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def get(self, user_id: uuid.UUID) -> AccountSettings:
        async with self._session_factory() as session:
            account = await session.scalar(
                select(AccountSettings).where(AccountSettings.user_id == user_id)
            )
            if account is not None:
                return account
            account = self._defaults(user_id)
            session.add(account)
            await session.commit()
            return account

    async def update_capital(
        self, user_id: uuid.UUID, payload: CapitalUpdate
    ) -> AccountSettings:
        async with self._session_factory() as session:
            account = await self._require(session, user_id)
            if account.capital_minor != payload.capital_minor:
                account.capital_minor = payload.capital_minor
                account.version += 1
                account.updated_at = utcnow()
            await session.commit()
            return account

    async def update_settings(
        self, user_id: uuid.UUID, payload: AccountSettingsUpdate
    ) -> AccountSettings:
        async with self._session_factory() as session:
            account = await self._require(session, user_id)
            changes = payload.model_dump(exclude_unset=True, exclude_none=True)
            if not changes:
                return account
            for field, value in changes.items():
                if getattr(account, field) != value:
                    setattr(account, field, value)
            account.version += 1
            account.updated_at = utcnow()
            await session.commit()
            return account

    async def _require(
        self, session: AsyncSession, user_id: uuid.UUID
    ) -> AccountSettings:
        account = await session.scalar(
            select(AccountSettings).where(AccountSettings.user_id == user_id)
        )
        if account is None:
            raise NotFound("Account settings are not initialised.")
        return account

    def _defaults(self, user_id: uuid.UUID) -> AccountSettings:
        s = self._settings
        return AccountSettings(
            user_id=user_id,
            capital_minor=s.default_capital_minor,
            risk_per_trade_bps=s.default_risk_per_trade_bps,
            daily_loss_limit_minor=s.default_daily_loss_limit_minor,
            weekly_loss_limit_minor=s.default_weekly_loss_limit_minor,
            max_positions=s.default_max_positions,
            max_consecutive_losses=s.default_max_consecutive_losses,
            max_portfolio_exposure_pct=s.default_max_portfolio_exposure_pct,
            min_rr=s.default_min_rr,
            max_spread_bps=s.default_max_spread_bps,
            min_net_edge_bps=s.default_min_net_edge_bps,
            min_score=s.default_min_score,
        )
