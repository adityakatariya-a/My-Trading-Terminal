"""Request-scoped service factories and the authenticated-caller dependency."""

from __future__ import annotations

from fastapi import Depends, Request

from app.services.accounts import AccountService
from app.services.analysis import AnalysisService
from app.services.analytics import AnalyticsService
from app.services.auth import SessionContext, get_auth_service, get_session_context
from app.services.instruments import InstrumentService
from app.services.paper import PaperService
from app.services.risk import RiskService
from app.services.signals import SignalService

def get_account_service(request: Request) -> AccountService:
    return AccountService(request.app.state.session_factory, request.app.state.settings)

def get_instrument_service(request: Request) -> InstrumentService:
    return InstrumentService(
        request.app.state.session_factory,
        request.app.state.settings,
        request.app.state.market_service,
    )

def get_analysis_service(
    request: Request,
    accounts: AccountService = Depends(get_account_service),
) -> AnalysisService:
    return AnalysisService(
        request.app.state.session_factory,
        request.app.state.settings,
        request.app.state.market_service,
        accounts,
    )

def get_signal_service(request: Request) -> SignalService:
    return SignalService(request.app.state.session_factory, request.app.state.settings)

def get_risk_service(request: Request) -> RiskService:
    return RiskService(request.app.state.session_factory, request.app.state.settings)

def get_paper_service(request: Request) -> PaperService:
    return PaperService(request.app.state.session_factory, request.app.state.settings)

def get_analytics_service(request: Request) -> AnalyticsService:
    return AnalyticsService(
        request.app.state.session_factory, request.app.state.settings
    )

CurrentUser = Depends(get_session_context)
AuthServiceDep = Depends(get_auth_service)

__all__ = [
    "CurrentUser",
    "SessionContext",
    "get_account_service",
    "get_instrument_service",
    "get_analysis_service",
    "get_signal_service",
    "get_risk_service",
    "get_paper_service",
    "get_analytics_service",
    "get_auth_service",
    "get_session_context",
]
