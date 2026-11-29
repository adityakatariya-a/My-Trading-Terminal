from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_account_service, get_risk_service
from app.schemas import (
    ExposureRead,
    PositionSizeRead,
    PositionSizeRequest,
    RiskEvaluateRequest,
    RiskValidationRead,
    RiskValidationRequest,
)
from app.services.accounts import AccountService
from app.services.auth import SessionContext, get_session_context
from app.services.risk import RiskService

router = APIRouter(prefix="/risk", tags=["risk"])


@router.post("/position-size", response_model=PositionSizeRead)
async def position_size(
    payload: PositionSizeRequest,
    context: SessionContext = Depends(get_session_context),
    accounts: AccountService = Depends(get_account_service),
    service: RiskService = Depends(get_risk_service),
) -> PositionSizeRead:
    account = await accounts.get(context.user_id)
    return PositionSizeRead(**service.position_size(account, payload))


@router.post("/validate", response_model=RiskValidationRead)
async def validate_trade(
    payload: RiskValidationRequest,
    context: SessionContext = Depends(get_session_context),
    accounts: AccountService = Depends(get_account_service),
    service: RiskService = Depends(get_risk_service),
) -> RiskValidationRead:
    account = await accounts.get(context.user_id)
    return RiskValidationRead(**await service.validate(context.user_id, account, payload))


@router.post("/evaluate")
async def evaluate_trade(
    payload: RiskEvaluateRequest,
    context: SessionContext = Depends(get_session_context),
    accounts: AccountService = Depends(get_account_service),
    service: RiskService = Depends(get_risk_service),
) -> dict:
    """Full Phase 6 trade plan, or a rejection listing every reason."""
    account = await accounts.get(context.user_id)
    return await service.evaluate_trade(context.user_id, account, payload)


@router.get("/exposure", response_model=ExposureRead)
async def get_exposure(
    context: SessionContext = Depends(get_session_context),
    accounts: AccountService = Depends(get_account_service),
    service: RiskService = Depends(get_risk_service),
) -> ExposureRead:
    account = await accounts.get(context.user_id)
    return ExposureRead(**await service.exposure(context.user_id, account))
