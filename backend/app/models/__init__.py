"""SQLAlchemy models.

Importing this package registers every table on :data:`Base.metadata`, which is
what Alembic autogenerates against. ``Base`` is re-exported so existing imports
(``from app.models import Base``) keep working.
"""

from __future__ import annotations

from app.db.base import Base
from app.models.analysis import AnalysisResult, RiskAssessment, Strategy, TradeSignal
from app.models.instruments import (
    Instrument,
    MarketSnapshot,
    Watchlist,
    WatchlistItem,
)
from app.models.market import (
    CacheEntry,
    DataQualityEvent,
    MarketCandle,
    MarketReference,
    ProviderHealth,
)
from app.models.system import ApiConnection, Notification
from app.models.trading import JournalEntry, PaperTrade, PerformanceMetric
from app.models.users import AccountSettings, AuthSession, User

__all__ = [
    "Base",
    # market data
    "MarketCandle",
    "MarketReference",
    "CacheEntry",
    "ProviderHealth",
    "DataQualityEvent",
    # identity / config
    "User",
    "AuthSession",
    "AccountSettings",
    # instruments
    "Instrument",
    "MarketSnapshot",
    "Watchlist",
    "WatchlistItem",
    # analysis
    "Strategy",
    "AnalysisResult",
    "TradeSignal",
    "RiskAssessment",
    # trading
    "PaperTrade",
    "JournalEntry",
    "PerformanceMetric",
    # system
    "ApiConnection",
    "Notification",
]
