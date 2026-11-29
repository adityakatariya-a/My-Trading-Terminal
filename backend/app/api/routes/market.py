from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.config import APP_VERSION
from app.schemas import CandleSeries, ErrorResponse, TickerQuote, Watchlist
from app.services.market_data import MarketDataService

router = APIRouter(prefix="/market", tags=["market"])


def get_service(request: Request) -> MarketDataService:
    return request.app.state.market_service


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
