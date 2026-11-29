from __future__ import annotations

import hmac
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import health, market
from app.config import APP_VERSION, Settings, get_settings
from app.db import build_engine, build_session_factory
from app.errors import EngineError
from app.providers import CoinbaseProvider, KrakenProvider
from app.services.cache import PostgresCache
from app.services.market_data import MarketDataService

logger = logging.getLogger(__name__)

AUTH_EXEMPT_PATHS = {"/healthz", "/docs", "/openapi.json", "/redoc"}


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(resolved)
        session_factory = build_session_factory(engine)
        providers = [
            CoinbaseProvider(timeout=resolved.market_http_timeout_seconds),
            KrakenProvider(timeout=resolved.market_http_timeout_seconds),
        ]
        service = MarketDataService(
            providers=providers,
            cache=PostgresCache(session_factory),
            settings=resolved,
            session_factory=session_factory,
        )

        app.state.settings = resolved
        app.state.engine = engine
        app.state.session_factory = session_factory
        app.state.market_service = service
        logger.info(
            "engine started version=%s providers=%s",
            APP_VERSION,
            service.provider_names,
        )
        try:
            yield
        finally:
            for provider in providers:
                await provider.aclose()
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
        if (
            token
            and request.url.path.startswith("/api/")
            and request.url.path not in AUTH_EXEMPT_PATHS
        ):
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

    app.include_router(health.router, prefix="/api/v1")
    app.include_router(market.router, prefix="/api/v1")

    @app.get("/healthz", include_in_schema=False)
    async def root_healthz() -> dict[str, str]:
        return {"status": "ok"}

    return app

