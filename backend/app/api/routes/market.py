from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.config import APP_VERSION
from app.errors import MarketDataUnavailable
from app.schemas import (
    CandleSeries,
    ErrorResponse,
    MarketOverviewRead,
    MarketPairsRead,
    MarketStatusRead,
    ReferenceListRead,
    StreamTickRead,
    TickerQuote,
    Watchlist,
)
from app.services.market_data import MarketDataService
from app.services.market_engine import MarketEngineService

router = APIRouter(prefix="/market", tags=["market"])


def get_service(request: Request) -> MarketDataService:
    return request.app.state.market_service


def get_engine(request: Request) -> MarketEngineService:
    return request.app.state.market_engine


@router.get(
    "/candles",
    response_model=CandleSeries,
    responses={503: {"model": ErrorResponse}},
    summary="Verified OHLCV candles",
)
async def get_candles(
    symbol: str = Query(..., examples=["BTC-USD"]),
    timeframe: str = Query("1m", examples=["1m", "5m", "15m", "1h", "1d"]),
    limit: int = Query(200, ge=20, le=2000),
    service: MarketDataService = Depends(get_service),
) -> CandleSeries:
    return await service.get_candles(symbol, timeframe, limit)


@router.get(
    "/ticker",
    response_model=TickerQuote,
    responses={503: {"model": ErrorResponse}},
    summary="Best bid/ask quote with spread",
)
async def get_ticker(
    symbol: str = Query(..., examples=["BTC-USD"]),
    service: MarketDataService = Depends(get_service),
) -> TickerQuote:
    return await service.get_ticker(symbol)


@router.get(
    "/providers",
    summary="Provider health (stored or live probe)",
)
async def get_providers(
    probe: bool = Query(False, description="Run a live latency probe"),
    service: MarketDataService = Depends(get_service),
):
    states = (
        await service.live_provider_states()
        if probe
        else await service.stored_provider_states()
    )
    return {"providers": states, "version": APP_VERSION}


@router.get("/watchlist", response_model=Watchlist)
async def get_watchlist(
    service: MarketDataService = Depends(get_service),
) -> Watchlist:
    return Watchlist(symbols=service.watchlist())


@router.get(
    "/overview",
    response_model=MarketOverviewRead,
    summary="Normalised market overview with provenance",
)
async def market_overview(
    symbols: str | None = Query(
        default=None, description="Comma-separated canonical symbols"
    ),
    engine: MarketEngineService = Depends(get_engine),
) -> MarketOverviewRead:
    wanted = [item for item in (symbols or "").split(",") if item.strip()] or None
    return await engine.overview(wanted)


@router.get(
    "/pairs",
    response_model=MarketPairsRead,
    responses={503: {"model": ErrorResponse}},
    summary="Tradable pairs advertised by the exchange",
)
async def market_pairs(
    limit: int = Query(500, ge=1, le=2000),
    engine: MarketEngineService = Depends(get_engine),
) -> MarketPairsRead:
    return await engine.pairs(limit=limit)


@router.get(
    "/reference",
    response_model=ReferenceListRead,
    responses={503: {"model": ErrorResponse}},
    summary="Aggregator reference data (always delayed)",
)
async def market_reference(
    limit: int = Query(50, ge=1, le=250),
    engine: MarketEngineService = Depends(get_engine),
) -> ReferenceListRead:
    return await engine.reference(limit=limit)


@router.get(
    "/status",
    response_model=MarketStatusRead,
    summary="Provider, rate-limit and stream connection health",
)
async def market_status(
    probe: bool = Query(False, description="Run live provider probes"),
    engine: MarketEngineService = Depends(get_engine),
) -> MarketStatusRead:
    return await engine.status(probe=probe)


@router.get("/live", response_model=list[StreamTickRead], summary="Latest streamed ticks")
async def market_live(request: Request) -> list[StreamTickRead]:
    stream = getattr(request.app.state, "stream", None)
    if stream is None:
        return []
    return [tick.to_schema() for tick in stream.latest_all()]


@router.get("/stream", summary="Server-sent events of live prices")
async def market_stream(
    request: Request,
    symbols: str | None = Query(default=None),
) -> StreamingResponse:
    stream = getattr(request.app.state, "stream", None)
    if stream is None or not stream.enabled:
        raise MarketDataUnavailable(details={"reason": "live stream is disabled"})
    wanted = {item.strip().upper() for item in (symbols or "").split(",") if item.strip()}

    async def events() -> AsyncIterator[bytes]:
        yield b": connected\n\n"
        async with stream.subscribe() as queue:
            for tick in stream.latest_all():
                if not wanted or tick.symbol in wanted:
                    yield _sse(tick)
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield b": keep-alive\n\n"
                    continue
                if not wanted or payload["symbol"] in wanted:
                    yield _sse_payload(payload)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"cache-control": "no-store", "x-accel-buffering": "no"},
    )


def _sse(tick) -> bytes:
    return _sse_payload(tick.to_dict())


def _sse_payload(payload: dict) -> bytes:
    return f"event: tick\ndata: {json.dumps(payload)}\n\n".encode("utf-8")
