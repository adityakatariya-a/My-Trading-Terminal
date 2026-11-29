from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Email, Password


class RegisterRequest(BaseModel):
    email: Email
    password: Password
    display_name: str = Field(min_length=1, max_length=120)


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=128)


class LogoutRequest(BaseModel):
    """Optional: revoke a specific session by token instead of the bearer."""

    token: str | None = Field(default=None, max_length=4096)


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str
    is_active: bool
    is_admin: bool
    created_at: datetime
    last_login_at: datetime | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserRead
