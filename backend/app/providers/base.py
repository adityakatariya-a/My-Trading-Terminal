from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

from app.schemas import Candle, ProviderState

SYMBOL_PATTERN = re.compile(r"^[A-Z0-9]{2,12}-[A-Z]{2,6}$")


def normalize_symbol(symbol: str) -> str:
    return symbol.strip().upper()


def is_valid_symbol(symbol: str) -> bool:
    return bool(SYMBOL_PATTERN.fullmatch(normalize_symbol(symbol)))


@dataclass(frozen=True)
class ProviderTicker:
    bid: float
    ask: float
    last: float
    volume_24h: float | None
    fetched_at: datetime


class MarketDataProvider(ABC):
    """A read-only market data source.

    Implementations must raise ProviderError instead of returning partial or
    invented data, so the service can fail over or report unavailability.
    """

    name: str
    supported_timeframes: tuple[str, ...]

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

    async def aclose(self) -> None:
        return None
