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


# --- Phase 3 domain errors -------------------------------------------------


class NotFound(EngineError):
    code = "NOT_FOUND"
    status_code = 404
    message = "The requested resource does not exist."


class Conflict(EngineError):
    code = "CONFLICT"
    status_code = 409
    message = "The request conflicts with the current state."


class Unauthorized(EngineError):
    code = "UNAUTHORIZED"
    status_code = 401
    message = "Authentication is required."


class Forbidden(EngineError):
    code = "FORBIDDEN"
    status_code = 403
    message = "You do not have access to this resource."


class AuthenticationFailed(Unauthorized):
    code = "AUTHENTICATION_FAILED"
    message = "Invalid email or password."


class RegistrationDisabled(Forbidden):
    code = "REGISTRATION_DISABLED"
    message = "Registration is disabled on this server."


class RiskLimitExceeded(EngineError):
    code = "RISK_LIMIT_EXCEEDED"
    status_code = 422
    message = "The trade violates the configured risk limits."


class InsufficientData(InvalidRequest):
    code = "INSUFFICIENT_DATA"
    message = "Not enough verified candles to run this analysis."


class ProviderError(Exception):
    """Raised inside a provider adapter; never leaks to the HTTP layer directly."""

    def __init__(self, provider: str, message: str) -> None:
        self.provider = provider
        self.message = message
        super().__init__(f"{provider}: {message}")


class ProviderUnsupported(ProviderError):
    pass
