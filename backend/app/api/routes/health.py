from __future__ import annotations

import logging
import time

from fastapi import APIRouter, Request
from sqlalchemy import text

from app.config import APP_VERSION
from app.schemas import DatabaseHealth, EngineHealth, ProviderState
from app.timeutils import utcnow

logger = logging.getLogger(__name__)

router = APIRouter(tags=["system"])


@router.get("/healthz", summary="Liveness probe (no auth)")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health", response_model=EngineHealth, summary="Engine and data health")
async def health(request: Request) -> EngineHealth:
    settings = request.app.state.settings
    engine = request.app.state.engine
    service = request.app.state.market_service

    database = await _check_database(engine)
    providers: list[ProviderState] = await service.stored_provider_states()
    provider_ok = any(state.status.value == "ok" for state in providers)

    return EngineHealth(
        status="ok" if database.status == "ok" and provider_ok else "degraded",
        version=APP_VERSION,
        time=utcnow(),
        database=database,
        providers=providers,
        llm_configured=settings.llm_configured,
    )


async def _check_database(engine) -> DatabaseHealth:
    started = time.perf_counter()
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except Exception:
        logger.exception("database health check failed")
        return DatabaseHealth(
            status="error",
            latency_ms=_elapsed_ms(started),
            error="database connection failed",
        )
    return DatabaseHealth(status="ok", latency_ms=_elapsed_ms(started))


def _elapsed_ms(started: float) -> int:
    return max(1, int((time.perf_counter() - started) * 1000))
