from __future__ import annotations

import math
import time
from datetime import datetime, timedelta, timezone

import httpx

from app.errors import ProviderError, ProviderUnsupported
from app.providers.base import (
    MarketDataProvider,
    ProviderTicker,
    is_valid_symbol,
    normalize_symbol,
)
from app.schemas import Candle, ProviderState, ProviderStatus
from app.timeutils import utcnow

KRAKEN_BASE_URL = "https://api.kraken.com"
INTERVAL_MINUTES = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "1d": 1440}
BASE_ALIASES = {"BTC": "XBT", "DOGE": "XDG"}
MAX_ROWS = 720


class KrakenProvider(MarketDataProvider):
    name = "kraken"
    supported_timeframes = tuple(INTERVAL_MINUTES)

    def __init__(
        self,
        *,
        base_url: str = KRAKEN_BASE_URL,
        timeout: float = 8.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout,
            headers={"User-Agent": "trading-intelligence/0.1"},
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _get(self, path: str, params: dict[str, str | int]) -> dict:
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(self.name, f"network error: {exc}") from exc

        if response.status_code == 429:
            raise ProviderError(self.name, "rate limited by Kraken")
        if response.status_code >= 400:
            raise ProviderError(self.name, f"HTTP {response.status_code}")

        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(self.name, "invalid JSON payload") from exc

        if not isinstance(payload, dict):
            raise ProviderError(self.name, "unexpected payload shape")

        errors = payload.get("error")
        if isinstance(errors, list) and errors:
            message = "; ".join(str(item) for item in errors)[:300]
            raise ProviderError(self.name, message)

        result = payload.get("result")
        if not isinstance(result, dict):
            raise ProviderError(self.name, "missing result payload")
        return result

    async def fetch_candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> list[Candle]:
        symbol = normalize_symbol(symbol)
        if not is_valid_symbol(symbol):
            raise ProviderError(self.name, f"invalid symbol {symbol!r}")
        if timeframe not in INTERVAL_MINUTES:
            raise ProviderUnsupported(
                self.name, f"timeframe {timeframe!r} is not supported"
            )

        minutes = INTERVAL_MINUTES[timeframe]
        result = await self._get(
            "/0/public/OHLC", params={"pair": _to_pair(symbol), "interval": minutes}
        )
        rows = next(
            (value for key, value in result.items() if key != "last" and isinstance(value, list)),
            None,
        )
        if not rows:
            raise ProviderError(self.name, "no candles returned")

        seconds = minutes * 60
        now = utcnow()
        candles: list[Candle] = []
        for row in rows:
            candle = _parse_row(row, seconds, now)
            if candle is not None:
                candles.append(candle)

        if not candles:
            raise ProviderError(self.name, "no valid candles returned")

        candles.sort(key=lambda item: item.open_time)
        return candles[-limit:]

    async def fetch_ticker(self, symbol: str) -> ProviderTicker:
        symbol = normalize_symbol(symbol)
        if not is_valid_symbol(symbol):
            raise ProviderError(self.name, f"invalid symbol {symbol!r}")

        result = await self._get("/0/public/Ticker", params={"pair": _to_pair(symbol)})
        entry = next(
            (value for value in result.values() if isinstance(value, dict)), None
        )
        if entry is None:
            raise ProviderError(self.name, "unexpected ticker payload")

        bid = _first_float(entry.get("b"), "bid")
        ask = _first_float(entry.get("a"), "ask")
        last = _first_float(entry.get("c"), "last")
        volume = _second_float(entry.get("v"))

        return ProviderTicker(
            bid=bid,
            ask=ask,
            last=last,
            volume_24h=volume,
            fetched_at=utcnow(),
        )

    async def ping(self) -> ProviderState:
        started = time.perf_counter()
        checked_at = utcnow()
        try:
            await self.fetch_ticker("BTC-USD")
        except ProviderError as exc:
            return ProviderState(
                provider=self.name,
                status=ProviderStatus.ERROR,
                latency_ms=_elapsed_ms(started),
                checked_at=checked_at,
                error=exc.message[:500],
                supported_timeframes=list(self.supported_timeframes),
            )
        return ProviderState(
            provider=self.name,
            status=ProviderStatus.OK,
            latency_ms=_elapsed_ms(started),
            checked_at=checked_at,
            supported_timeframes=list(self.supported_timeframes),
        )


def _to_pair(symbol: str) -> str:
    base, quote = symbol.split("-", 1)
    return f"{BASE_ALIASES.get(base, base)}{quote}"


def _parse_row(row: object, seconds: int, now: datetime) -> Candle | None:
    if not isinstance(row, list) or len(row) < 7:
        return None
    try:
        timestamp = int(row[0])
        open_, high, low, close, volume = (float(v) for v in row[1:6])
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (open_, high, low, close, volume)):
        return None

    open_time = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    if open_time > now:
        return None
    try:
        return Candle(
            open_time=open_time,
            open=open_,
            high=high,
            low=low,
            close=close,
            volume=volume,
            is_final=open_time + timedelta(seconds=seconds) <= now,
        )
    except ValueError:
        return None


def _first_float(value: object, field: str) -> float:
    if not isinstance(value, list) or not value:
        raise ProviderError("kraken", f"missing {field}")
    try:
        parsed = float(value[0])
    except (TypeError, ValueError) as exc:
        raise ProviderError("kraken", f"invalid {field}") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ProviderError("kraken", f"invalid {field}")
    return parsed


def _second_float(value: object) -> float | None:
    if not isinstance(value, list) or len(value) < 2:
        return None
    try:
        parsed = float(value[1])
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed < 0:
        return None
    return parsed


def _elapsed_ms(started: float) -> int:
    return max(1, int((time.perf_counter() - started) * 1000))
