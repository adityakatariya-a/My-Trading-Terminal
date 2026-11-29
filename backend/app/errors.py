"""Typed domain errors mapped to explicit HTTP responses."""

from __future__ import annotations

from typing import Any


class EngineError(Exception):
    code = "ENGINE_ERROR"
    status_code = 500
    message = "Unexpected engine error."

    def __init__(
        self,
        message: str | None = None,
        *,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.message
        self.details = details
        super().__init__(self.message)


class InvalidRequest(EngineError):
    code = "INVALID_REQUEST"
    status_code = 422
    message = "The request is invalid."


class UnsupportedSymbol(InvalidRequest):
    code = "UNSUPPORTED_SYMBOL"
    message = "Symbol must look like BTC-USD."


class UnsupportedTimeframe(InvalidRequest):
    code = "UNSUPPORTED_TIMEFRAME"
    message = "Requested timeframe is not supported."


class MarketDataUnavailable(EngineError):
    code = "MARKET_DATA_UNAVAILABLE"
    status_code = 503
    message = "No market data provider could return verified data."


class ProviderError(Exception):
    """Raised inside a provider adapter; never leaks to the HTTP layer directly."""

    def __init__(self, provider: str, message: str) -> None:
        self.provider = provider
        self.message = message
        super().__init__(f"{provider}: {message}")


class ProviderUnsupported(ProviderError):
    pass
