from __future__ import annotations

import asyncio
import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import (
    account,
    analysis,
    analytics,
    auth,
    health,
    instruments,
    market,
    paper,
    risk,
    signals,
    stream,
)
from app.config import APP_VERSION, Settings, get_settings
from app.db import build_engine, build_session_factory
from app.errors import EngineError
from app.providers import (
    BinanceProvider,
    CoinbaseProvider,
    CoinGeckoProvider,
    KrakenProvider,
)
from app.services.background import metrics_refresh_loop
from app.services.bootstrap import ensure_seed_data
from app.services.market_data import MarketDataService
from app.services.market_engine import MarketEngineService
from app.services.redis_cache import build_cache
from app.services.streaming import StreamManager

logger = logging.getLogger(__name__)

AUTH_EXEMPT_PATHS = {"/healthz", "/docs", "/openapi.json", "/redoc"}
AUTH_EXEMPT_PREFIXES = ("/api/v1/auth/",)


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(resolved)
        session_factory = build_session_factory(engine)
        # Binance is primary (native 3m candles, best liquidity). Coinbase and
        # Kraken remain as automatic failover adapters.
        providers = [
            BinanceProvider(timeout=resolved.market_http_timeout_seconds),
            CoinbaseProvider(timeout=resolved.market_http_timeout_seconds),
            KrakenProvider(timeout=resolved.market_http_timeout_seconds),
        ]
        coingecko = CoinGeckoProvider(api_key=resolved.coingecko_api_key)
        cache = build_cache(resolved, session_factory)
        service = MarketDataService(
            providers=providers,
            cache=cache,
            settings=resolved,
            session_factory=session_factory,
        )

        stream_manager = StreamManager(
            settings=resolved,
            providers=providers,
            cache=cache,
        )
        market_engine = MarketEngineService(
            settings=resolved,
            providers=providers,
            market_service=service,
            cache=cache,
            session_factory=session_factory,
            coingecko=coingecko,
            stream=stream_manager,
        )

        app.state.settings = resolved
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.market_service = service
        app.state.market_engine = market_engine
        app.state.stream = stream_manager
        app.state.coingecko = coingecko

        await ensure_seed_data(session_factory)

        if resolved.enable_streaming:
            stream_manager.start()

        background: asyncio.Task | None = None
        if resolved.enable_background_tasks:
            background = asyncio.create_task(
                metrics_refresh_loop(session_factory, resolved)
            )

        logger.info(
            "engine started version=%s providers=%s",
            APP_VERSION,
            service.provider_names,
        )
        try:
            yield
        finally:
            if background is not None:
                background.cancel()
                try:
                    await background
                except (asyncio.CancelledError, Exception):
                    pass
            await stream_manager.stop()
            for provider in providers:
                await provider.aclose()
            await coingecko.aclose()
            await engine.dispose()

    app = FastAPI(
        title="Trading Intelligence Engine",
        version=APP_VERSION,
        description=(
            "Deterministic market data and trading analysis engine. "
            "Read-only market data; paper trading only."
        ),
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def require_engine_token(request: Request, call_next):
        token = resolved.engine_api_token
        path = request.url.path
        exempt = path in AUTH_EXEMPT_PATHS or any(
            path.startswith(prefix) for prefix in AUTH_EXEMPT_PREFIXES
        )
        if token and path.startswith("/api/") and not exempt:
            supplied = request.headers.get("x-engine-token", "")
            if not hmac.compare_digest(supplied, token):
                return JSONResponse(
                    status_code=401,
                    content={
                        "error": {
                            "code": "UNAUTHORIZED",
                            "message": "Missing or invalid engine token.",
                        }
                    },
                )
        return await call_next(request)

    @app.exception_handler(EngineError)
    async def handle_engine_error(_: Request, exc: EngineError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                },
                "data_status": "unavailable",
            },
        )

    api_prefix = "/api/v1"
    app.include_router(health.router, prefix=api_prefix)
    app.include_router(market.router, prefix=api_prefix)
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(account.router, prefix=api_prefix)
    app.include_router(instruments.router, prefix=api_prefix)
    app.include_router(analysis.router, prefix=api_prefix)
    app.include_router(signals.router, prefix=api_prefix)
    app.include_router(risk.router, prefix=api_prefix)
    app.include_router(paper.router, prefix=api_prefix)
    app.include_router(analytics.router, prefix=api_prefix)
    app.include_router(stream.router)

    @app.get("/healthz", include_in_schema=False)
    async def root_healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app
