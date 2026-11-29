"""Authentication and session lifecycle.

Passwords are hashed with scrypt; tokens are signed JWTs that reference a
server-side ``auth_sessions`` row so logout can revoke them immediately.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from app.config import Settings
from app.errors import (
    AuthenticationFailed,
    Conflict,
    RegistrationDisabled,
    Unauthorized,
)
from app.models import AccountSettings, AuthSession, User
from app.schemas import LoginRequest, RegisterRequest
from app.security import (
    decode_access_token,
    hash_password,
    issue_access_token,
    verify_password,
)
from app.security.tokens import IssuedToken
from app.timeutils import utcnow

_bearer = HTTPBearer(auto_error=False)

@dataclass(frozen=True)
class SessionContext:
    """What the request needs to know about the caller, without a live session."""

    user_id: uuid.UUID
    email: str
    display_name: str
    jti: str


class AuthService:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._session_factory = session_factory
        self._settings = settings

    async def register(self, payload: RegisterRequest) -> User:
        if not self._settings.allow_registration:
            raise RegistrationDisabled()
        async with self._session_factory() as session:
            existing = await session.scalar(
                select(User.id).where(User.email == payload.email)
            )
            if existing is not None:
                raise Conflict("An account with this email already exists.")
            user = User(
                email=payload.email,
                password_hash=hash_password(payload.password),
                display_name=payload.display_name.strip(),
            )
            session.add(user)
            await session.flush()
            session.add(self._default_account(user.id))
            try:
                await session.commit()
            except IntegrityError as exc:
                await session.rollback()
                raise Conflict("An account with this email already exists.") from exc
            return user

    async def login(
        self,
        payload: LoginRequest,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[IssuedToken, User]:
        async with self._session_factory() as session:
            user = await session.scalar(
                select(User).where(User.email == payload.email)
            )
            if user is None or not verify_password(payload.password, user.password_hash):
                raise AuthenticationFailed()
            if not user.is_active:
                raise Unauthorized("This account is disabled.")

            issued = issue_access_token(user.id, self._settings)
            session.add(
                AuthSession(
                    user_id=user.id,
                    jti=issued.jti,
                    issued_at=issued.issued_at,
                    expires_at=issued.expires_at,
                    user_agent=(user_agent or "")[:255] or None,
                    ip_address=(ip_address or "")[:64] or None,
                )
            )
            user.last_login_at = utcnow()
            await session.commit()
            return issued, user

    async def logout(self, jti: str) -> None:
        async with self._session_factory() as session:
            row = await session.scalar(select(AuthSession).where(AuthSession.jti == jti))
            if row is not None and row.revoked_at is None:
                row.revoked_at = utcnow()
                await session.commit()

    async def authenticate(self, token: str) -> SessionContext:
        payload = decode_access_token(token, self._settings)
        try:
            user_id = uuid.UUID(str(payload["sub"]))
        except (KeyError, ValueError) as exc:
            raise Unauthorized("The access token is invalid.") from exc
        jti = str(payload.get("jti", ""))

        async with self._session_factory() as session:
            record = await session.scalar(
                select(AuthSession).where(AuthSession.jti == jti)
            )
            now = datetime.now(timezone.utc)
            if record is None or record.revoked_at is not None:
                raise Unauthorized("This session is no longer valid.")
            expires = record.expires_at
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
            if expires <= now:
                raise Unauthorized("This session has expired.")
            if record.user_id != user_id:
                raise Unauthorized("The access token is invalid.")
            user = await session.get(User, user_id)
            if user is None or not user.is_active:
                raise Unauthorized("This account is disabled.")
            return SessionContext(
                user_id=user.id,
                email=user.email,
                display_name=user.display_name,
                jti=jti,
            )

    async def user_by_id(self, user_id: uuid.UUID) -> User:
        async with self._session_factory() as session:
            user = await session.scalar(
                select(User)
                .options(selectinload(User.account))
                .where(User.id == user_id)
            )
            if user is None:
                raise Unauthorized("This account no longer exists.")
            return user

    def _default_account(self, user_id: uuid.UUID) -> AccountSettings:
        s = self._settings
        return AccountSettings(
            user_id=user_id,
            capital_minor=s.default_capital_minor,
            risk_per_trade_bps=s.default_risk_per_trade_bps,
            daily_loss_limit_minor=s.default_daily_loss_limit_minor,
            weekly_loss_limit_minor=s.default_weekly_loss_limit_minor,
            max_positions=s.default_max_positions,
            min_rr=s.default_min_rr,
            max_spread_bps=s.default_max_spread_bps,
            min_net_edge_bps=s.default_min_net_edge_bps,
            min_score=s.default_min_score,
        )

def get_auth_service(request: Request) -> AuthService:
    return AuthService(request.app.state.session_factory, request.app.state.settings)

async def get_session_context(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    service: AuthService = Depends(get_auth_service),
) -> SessionContext:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise Unauthorized("A bearer access token is required.")
    return await service.authenticate(credentials.credentials)
