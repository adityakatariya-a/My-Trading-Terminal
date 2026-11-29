from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_account_service
from app.schemas import (
    AccountSettingsRead,
    AccountSettingsUpdate,
    CapitalRead,
    CapitalUpdate,
)
from app.services.accounts import AccountService
from app.services.auth import SessionContext, get_session_context

router = APIRouter(prefix="/account", tags=["account"])


@router.get("/capital", response_model=CapitalRead)
async def get_capital(
    context: SessionContext = Depends(get_session_context),
    service: AccountService = Depends(get_account_service),
) -> CapitalRead:
    account = await service.get(context.user_id)
    return CapitalRead(
        capital_minor=account.capital_minor,
        currency=account.base_currency,
        version=account.version,
        updated_at=account.updated_at,
    )


@router.put("/capital", response_model=CapitalRead)
async def update_capital(
    payload: CapitalUpdate,
    context: SessionContext = Depends(get_session_context),
    service: AccountService = Depends(get_account_service),
) -> CapitalRead:
    account = await service.update_capital(context.user_id, payload)
    return CapitalRead(
        capital_minor=account.capital_minor,
        currency=account.base_currency,
        version=account.version,
        updated_at=account.updated_at,
    )


@router.get("/settings", response_model=AccountSettingsRead)
async def get_settings(
    context: SessionContext = Depends(get_session_context),
    service: AccountService = Depends(get_account_service),
) -> AccountSettingsRead:
    return AccountSettingsRead.model_validate(await service.get(context.user_id))


@router.put("/settings", response_model=AccountSettingsRead)
async def update_settings(
    payload: AccountSettingsUpdate,
    context: SessionContext = Depends(get_session_context),
    service: AccountService = Depends(get_account_service),
) -> AccountSettingsRead:
    account = await service.update_settings(context.user_id, payload)
    return AccountSettingsRead.model_validate(account)
