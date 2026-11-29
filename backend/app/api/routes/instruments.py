from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_instrument_service
from app.schemas import CandleListRead, InstrumentRead, SnapshotRead
from app.services.auth import SessionContext, get_session_context
from app.services.instruments import InstrumentService

router = APIRouter(prefix="/instruments", tags=["markets"])


@router.get("", response_model=list[InstrumentRead])
async def list_instruments(
    q: str | None = Query(default=None, max_length=32),
    context: SessionContext = Depends(get_session_context),
    service: InstrumentService = Depends(get_instrument_service),
) -> list[InstrumentRead]:
    rows = await service.list(search=q)
    return [InstrumentRead.model_validate(row) for row in rows]


@router.get("/search", response_model=list[InstrumentRead])
async def search_instruments(
    q: str = Query(..., min_length=1, max_length=32),
    context: SessionContext = Depends(get_session_context),
    service: InstrumentService = Depends(get_instrument_service),
) -> list[InstrumentRead]:
    rows = await service.list(search=q)
    return [InstrumentRead.model_validate(row) for row in rows]


@router.get("/snapshots", response_model=list[SnapshotRead])
async def list_snapshots(
    symbols: str | None = Query(default=None, description="Comma-separated symbols"),
    context: SessionContext = Depends(get_session_context),
    service: InstrumentService = Depends(get_instrument_service),
) -> list[SnapshotRead]:
    wanted = [s for s in (symbols or "").split(",") if s.strip()] or None
    rows = await service.latest_snapshots(wanted)
    return [SnapshotRead.model_validate(row) for row in rows]


@router.get("/{symbol}/snapshot", response_model=SnapshotRead)
async def get_snapshot(
    symbol: str,
    context: SessionContext = Depends(get_session_context),
    service: InstrumentService = Depends(get_instrument_service),
) -> SnapshotRead:
    snapshot = await service.refresh_snapshot(symbol)
    return SnapshotRead.model_validate(snapshot)


@router.get("/{symbol}/candles", response_model=CandleListRead)
async def get_candles(
    symbol: str,
    timeframe: str = Query("15m", examples=["1m", "5m", "15m", "1h", "1d"]),
    limit: int = Query(200, ge=20, le=1000),
    context: SessionContext = Depends(get_session_context),
    service: InstrumentService = Depends(get_instrument_service),
) -> CandleListRead:
    return await service.candles(symbol, timeframe, limit)
