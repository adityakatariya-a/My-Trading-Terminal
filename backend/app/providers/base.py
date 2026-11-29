from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime

from app.schemas import Candle, ProviderState

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{2,12}-[A-Z]{2,6}$")

# Quote assets we treat as USD equivalents. A USDT pair is *not* a USD pair:
# callers must surface the real quote asset and label the proxy explicitly.
USD_QUOTES = frozenset({"USD", "USDT", "USDC", "BUSD", "FDUSD", "DAI"})

def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper().replace("/", "-").replace("_", "-")

def is_valid_symbol(symbol: str) -> bool:
    return bool(SYMBOL_PATTERN.fullmatch(normalize_symbol(symbol)))

@dataclass(frozen=True)
class ProviderTicker:
    bid: float
    ask: float
    last: float
    volume_24h: float | None
    fetched_at: datetime
    change_24h_pct: float | None = None

@dataclass(frozen=True)
class ProviderInstrument:
    """A tradable pair as advertised by one exchange.

    ``symbol`` is the exchange-native symbol (e.g. ``BTCUSDT``); ``pair`` is the
    canonical ``BASE-QUOTE`` form used across the application.
    """

    symbol: str
    pair: str
    base_asset: str
    quote_asset: str
    exchange: str
    status: str = "trading"
    tick_size: float | None = None
    min_notional: float | None = None

@dataclass(frozen=True)
class RateLimitSnapshot:
    provider: str
    used_weight_1m: int | None = None
    limit_weight_1m: int | None = None
    remaining: int | None = None
    retry_after_seconds: float | None = None
    observed_at: datetime | None = None
    notes: list[str] = field(default_factory=list)

class MarketDataProvider(ABC):
    """A read-only market data source.

    Implementations must raise ProviderError instead of returning partial or
    invented data, so the service can fail over or report unavailability.
    """

    name: str
    supported_timeframes: tuple[str, ...]
    exchange: str = ""
    kind: str = "exchange"
    # Stream endpoints in priority order. Empty when the provider has no stream.
    stream_urls: tuple[str, ...] = ()

    @abstractmethod
    async def fetch_candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> list[Candle]:
        raise NotImplementedError

    @abstractmethod
    async def fetch_ticker(self, symbol: str) -> ProviderTicker:
        raise NotImplementedError

    @abstractmethod
    async def ping(self) -> ProviderState:
        raise NotImplementedError

    async def fetch_instruments(self) -> list[ProviderInstrument]:
        """Return the tradable catalogue. Providers without one return []."""
        return []

    def to_exchange_symbol(self, symbol: str) -> str:
        """Map a canonical ``BASE-QUOTE`` symbol to the exchange-native symbol."""
        return normalize_symbol(symbol).replace("-", "")

    def to_canonical_symbol(self, exchange_symbol: str) -> str:
        """Map an exchange-native symbol back to ``BASE-QUOTE`` (best effort)."""
        return exchange_symbol.upper()

    def pair_assets(self, symbol: str) -> tuple[str, str]:
        """Return ``(base, quote)`` for a canonical symbol."""
        base, _, quote = normalize_symbol(symbol).partition("-")
        return base, quote or "USD"

    def rate_limit_snapshot(self) -> RateLimitSnapshot:
        return RateLimitSnapshot(provider=self.name)

    async def aclose(self) -> None:
        return None
