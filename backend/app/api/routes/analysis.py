from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_analysis_service
from app.schemas import AnalysisRead, AnalysisRequest, AnalysisSummary
from app.services.analysis import AnalysisService
from app.services.auth import SessionContext, get_session_context

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.post("/run", response_model=AnalysisRead, status_code=201)
async def run_analysis(
    payload: AnalysisRequest,
    context: SessionContext = Depends(get_session_context),
    service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisRead:
    record = await service.run(context.user_id, payload)
    return AnalysisRead.model_validate(record.result)


@router.get("/history", response_model=list[AnalysisSummary])
async def analysis_history(
    symbol: str | None = Query(default=None, max_length=32),
    limit: int = Query(50, ge=1, le=200),
    context: SessionContext = Depends(get_session_context),
    service: AnalysisService = Depends(get_analysis_service),
) -> list[AnalysisSummary]:
    rows = await service.history(context.user_id, symbol=symbol, limit=limit)
    return [AnalysisSummary.model_validate(row) for row in rows]


@router.get("/{analysis_id}", response_model=AnalysisRead)
async def get_analysis(
    analysis_id: uuid.UUID,
    context: SessionContext = Depends(get_session_context),
    service: AnalysisService = Depends(get_analysis_service),
) -> AnalysisRead:
    record = await service.get(context.user_id, analysis_id)
    return AnalysisRead.model_validate(record.result)
