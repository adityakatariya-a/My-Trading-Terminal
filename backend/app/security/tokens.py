"""JWT issuing and verification (HS256).

The token is a signed *reference* to a server-side session row. Logout revokes
the row, so a stolen token stops working immediately rather than at expiry.
"""

from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt

from app.config import Settings
from app.errors import Unauthorized


@dataclass(frozen=True)
class IssuedToken:
    token: str
    jti: str
    issued_at: datetime
    expires_at: datetime


def _now() -> datetime:
    return datetime.now(timezone.utc)


def new_jti() -> str:
    return secrets.token_hex(16)


def issue_access_token(
    user_id: uuid.UUID,
    settings: Settings,
    *,
    jti: str | None = None,
    ttl_minutes: int | None = None,
) -> IssuedToken:
    issued_at = _now()
    expires_at = issued_at + timedelta(
        minutes=ttl_minutes if ttl_minutes is not None else settings.access_token_ttl_minutes
    )
    token_id = jti or new_jti()
    payload = {
        "sub": str(user_id),
        "jti": token_id,
        "iss": settings.jwt_issuer,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
        "type": "access",
    }
    token = jwt.encode(
        payload, settings.jwt_secret, algorithm=settings.jwt_algorithm
    )
    return IssuedToken(
        token=token, jti=token_id, issued_at=issued_at, expires_at=expires_at
    )


def decode_access_token(token: str, settings: Settings) -> dict:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("The access token has expired.") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthorized("The access token is invalid.") from exc
    if payload.get("type") != "access":
        raise Unauthorized("The access token is invalid.")
    return payload
