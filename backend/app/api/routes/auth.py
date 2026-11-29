from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.schemas import LoginRequest, RegisterRequest, TokenResponse, UserRead
from app.services.auth import (
    AuthService,
    SessionContext,
    get_auth_service,
    get_session_context,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserRead, status_code=201)
async def register(
    payload: RegisterRequest,
    service: AuthService = Depends(get_auth_service),
) -> UserRead:
    user = await service.register(payload)
    return UserRead.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    issued, user = await service.login(
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    return TokenResponse(
        access_token=issued.token,
        expires_at=issued.expires_at,
        user=UserRead.model_validate(user),
    )


@router.post("/logout", status_code=204)
async def logout(
    context: SessionContext = Depends(get_session_context),
    service: AuthService = Depends(get_auth_service),
) -> Response:
    await service.logout(context.jti)
    return Response(status_code=204)


@router.get("/me", response_model=UserRead)
async def me(
    context: SessionContext = Depends(get_session_context),
    service: AuthService = Depends(get_auth_service),
) -> UserRead:
    user = await service.user_by_id(context.user_id)
    return UserRead.model_validate(user)
