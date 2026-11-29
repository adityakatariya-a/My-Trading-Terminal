from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import get_analytics_service
from app.schemas import AnalyticsRead
from app.services.analytics import AnalyticsService
from app.services.auth import SessionContext, get_session_context

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("", response_model=AnalyticsRead)
async def get_analytics(
    context: SessionContext = Depends(get_session_context),
    service: AnalyticsService = Depends(get_analytics_service),
) -> AnalyticsRead:
    return AnalyticsRead(**await service.compute(context.user_id))
