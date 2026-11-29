from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_paper_service
from app.schemas import (
    JournalCreate,
    JournalRead,
    PaperTradeClose,
    PaperTradeCreate,
    PaperTradeRead,
    PaperTradeUpdate,
)
from app.services.auth import SessionContext, get_session_context
from app.services.paper import PaperService

router = APIRouter(prefix="/paper", tags=["paper"])


@router.post("/trades", response_model=PaperTradeRead, status_code=201)
async def open_trade(
    payload: PaperTradeCreate,
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> PaperTradeRead:
    return PaperTradeRead.model_validate(await service.open(context.user_id, payload))


@router.get("/trades", response_model=list[PaperTradeRead])
async def list_trades(
    status: str | None = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> list[PaperTradeRead]:
    rows = await service.list(context.user_id, status=status, limit=limit)
    return [PaperTradeRead.model_validate(row) for row in rows]


@router.get("/trades/{trade_id}", response_model=PaperTradeRead)
async def get_trade(
    trade_id: uuid.UUID,
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> PaperTradeRead:
    return PaperTradeRead.model_validate(await service.get(context.user_id, trade_id))


@router.patch("/trades/{trade_id}", response_model=PaperTradeRead)
async def update_trade(
    trade_id: uuid.UUID,
    payload: PaperTradeUpdate,
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> PaperTradeRead:
    trade = await service.update(context.user_id, trade_id, payload)
    return PaperTradeRead.model_validate(trade)


@router.post("/trades/{trade_id}/close", response_model=PaperTradeRead)
async def close_trade(
    trade_id: uuid.UUID,
    payload: PaperTradeClose,
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> PaperTradeRead:
    trade = await service.close(context.user_id, trade_id, payload)
    return PaperTradeRead.model_validate(trade)


@router.post("/journal", response_model=JournalRead, status_code=201)
async def add_journal(
    payload: JournalCreate,
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> JournalRead:
    return JournalRead.model_validate(await service.add_journal(context.user_id, payload))


@router.get("/journal", response_model=list[JournalRead])
async def list_journal(
    limit: int = Query(100, ge=1, le=500),
    context: SessionContext = Depends(get_session_context),
    service: PaperService = Depends(get_paper_service),
) -> list[JournalRead]:
    rows = await service.journal(context.user_id, limit=limit)
    return [JournalRead.model_validate(row) for row in rows]
