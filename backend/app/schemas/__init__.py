"""Pydantic request/response schemas, grouped by domain.

Re-exported here so ``from app.schemas import X`` continues to work for the
Phase 0 market-data code.
"""

from __future__ import annotations

from app.schemas.account import (
    AccountSettingsRead,
    AccountSettingsUpdate,
    CapitalRead,
    CapitalUpdate,
)
from app.schemas.analysis import AnalysisRead, AnalysisRequest, AnalysisSummary
from app.schemas.analytics import AnalyticsRead, PeriodSummary
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RegisterRequest,
    TokenResponse,
    UserRead,
)
from app.schemas.instruments import (
    CandleListRead,
    InstrumentRead,
    SnapshotRead,
    WatchlistCreate,
    WatchlistRead,
)
from app.schemas.market import (
    Candle,
    CandleSeries,
    DatabaseHealth,
    DataStatus,
    EngineHealth,
    ErrorDetail,
    ErrorResponse,
    ProviderState,
    ProviderStatus,
    TIMEFRAMES,
    TickerQuote,
    Watchlist,
)
from app.schemas.market_engine import (
    ConnectionHealthRead,
    MarketOverviewRead,
    MarketPairRead,
    MarketPairsRead,
    MarketQuoteRead,
    MarketStatusRead,
    ProviderStatusRead,
    ReferenceCoinRead,
    ReferenceListRead,
    StreamTickRead,
    UnavailableQuote,
)
from app.schemas.paper import (
    JournalCreate,
    JournalRead,
    PaperTradeClose,
    PaperTradeCreate,
    PaperTradeRead,
    PaperTradeUpdate,
)
from app.schemas.risk import (
    ExposureRead,
    PositionSizeRead,
    PositionSizeRequest,
    RiskEvaluateRequest,
    RiskValidationRead,
    RiskValidationRequest,
)
from app.schemas.signals import SignalCreate, SignalRead, SignalStatusUpdate

__all__ = [
    # market (phase 0)
    "Candle",
    "CandleSeries",
    "DatabaseHealth",
    "DataStatus",
    "EngineHealth",
    "ErrorDetail",
    "ErrorResponse",
    "ProviderState",
    "ProviderStatus",
    "TickerQuote",
    "Watchlist",
    "TIMEFRAMES",
    # auth
    "RegisterRequest",
    "LoginRequest",
    "LogoutRequest",
    "TokenResponse",
    "UserRead",
    # account
    "CapitalRead",
    "CapitalUpdate",
    "AccountSettingsRead",
    "AccountSettingsUpdate",
    # instruments
    "InstrumentRead",
    "SnapshotRead",
    "CandleListRead",
    "WatchlistCreate",
    "WatchlistRead",
    # analysis
    "AnalysisRequest",
    "AnalysisRead",
    "AnalysisSummary",
    # signals
    "SignalCreate",
    "SignalRead",
    "SignalStatusUpdate",
    # risk
    "PositionSizeRequest",
    "PositionSizeRead",
    "RiskValidationRequest",
    "RiskValidationRead",
    "RiskEvaluateRequest",
    "ExposureRead",
    # paper
    "PaperTradeCreate",
    "PaperTradeUpdate",
    "PaperTradeClose",
    "PaperTradeRead",
    "JournalCreate",
    "JournalRead",
    # market engine
    "MarketQuoteRead",
    "MarketOverviewRead",
    "UnavailableQuote",
    "MarketStatusRead",
    "ConnectionHealthRead",
    "ProviderStatusRead",
    "MarketPairRead",
    "MarketPairsRead",
    "ReferenceCoinRead",
    "ReferenceListRead",
    "StreamTickRead",
    # analytics
    "AnalyticsRead",
    "PeriodSummary",
]
