from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_signal_service
from app.schemas import SignalCreate, SignalRead, SignalStatusUpdate
from app.services.auth import SessionContext, get_session_context
from app.services.signals import SignalService

router = APIRouter(prefix="/signals", tags=["signals"])


@router.post("", response_model=SignalRead, status_code=201)
async def create_signal(
    payload: SignalCreate,
    context: SessionContext = Depends(get_session_context),
    service: SignalService = Depends(get_signal_service),
) -> SignalRead:
    signal = await service.create(context.user_id, payload)
    return SignalRead.model_validate(signal)


@router.get("", response_model=list[SignalRead])
async def list_signals(
    status: str | None = Query(default=None),
    symbol: str | None = Query(default=None, max_length=32),
    limit: int = Query(50, ge=1, le=200),
    context: SessionContext = Depends(get_session_context),
    service: SignalService = Depends(get_signal_service),
) -> list[SignalRead]:
    rows = await service.list(
        context.user_id, status=status, symbol=symbol, limit=limit
    )
    return [SignalRead.model_validate(row) for row in rows]


@router.get("/{signal_id}", response_model=SignalRead)
async def get_signal(
    signal_id: uuid.UUID,
    context: SessionContext = Depends(get_session_context),
    service: SignalService = Depends(get_signal_service),
) -> SignalRead:
    return SignalRead.model_validate(await service.get(context.user_id, signal_id))


@router.patch("/{signal_id}/status", response_model=SignalRead)
async def update_signal_status(
    signal_id: uuid.UUID,
    payload: SignalStatusUpdate,
    context: SessionContext = Depends(get_session_context),
    service: SignalService = Depends(get_signal_service),
) -> SignalRead:
    signal = await service.update_status(context.user_id, signal_id, payload)
    return SignalRead.model_validate(signal)
