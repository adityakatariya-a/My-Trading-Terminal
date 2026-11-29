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

COINBASE_BASE_URL = "https://api.exchange.coinbase.com"
GRANULARITY = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "1d": 86400}
MAX_PAGE = 300


class CoinbaseProvider(MarketDataProvider):
    name = "coinbase"
    supported_timeframes = tuple(GRANULARITY)

    def __init__(
        self,
        *,
        base_url: str = COINBASE_BASE_URL,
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

    async def _get(self, path: str, params: dict[str, str | int]) -> object:
        try:
            response = await self._client.get(path, params=params)
        except httpx.HTTPError as exc:
            raise ProviderError(self.name, f"network error: {exc}") from exc

        if response.status_code == 429:
            raise ProviderError(self.name, "rate limited by Coinbase")
        if response.status_code >= 400:
            message = "unexpected response"
            try:
                body = response.json()
                if isinstance(body, dict) and isinstance(body.get("message"), str):
                    message = body["message"]
            except ValueError:
                pass
            raise ProviderError(
                self.name, f"HTTP {response.status_code}: {message}"
            )

        try:
            return response.json()
        except ValueError as exc:
            raise ProviderError(self.name, "invalid JSON payload") from exc

    async def fetch_candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> list[Candle]:
        symbol = normalize_symbol(symbol)
        if not is_valid_symbol(symbol):
            raise ProviderError(self.name, f"invalid symbol {symbol!r}")
        if timeframe not in GRANULARITY:
            raise ProviderUnsupported(
                self.name, f"timeframe {timeframe!r} is not supported"
            )

        granularity = GRANULARITY[timeframe]
        now = utcnow()
        end = now
        collected: dict[int, Candle] = {}
        max_iterations = math.ceil(limit / MAX_PAGE) + 2

        for _ in range(max_iterations):
            if len(collected) >= limit:
                break
            batch = min(MAX_PAGE, limit - len(collected) + 1)
            start = end - timedelta(seconds=granularity * batch)
            payload = await self._get(
                f"/products/{symbol}/candles",
                params={
                    "granularity": granularity,
                    "start": _iso(start),
                    "end": _iso(end),
                },
            )
            if not isinstance(payload, list):
                raise ProviderError(self.name, "unexpected candles payload")

            added = 0
            for row in payload:
                candle = _parse_row(row, granularity, now)
                if candle is None:
                    continue
                key = int(candle.open_time.timestamp())
                if key not in collected:
                    added += 1
                collected[key] = candle

            if added == 0:
                break
            end = start + timedelta(seconds=granularity)

        if not collected:
            raise ProviderError(self.name, "no candles returned")

        ordered = [collected[key] for key in sorted(collected)]
        return ordered[-limit:]

    async def fetch_ticker(self, symbol: str) -> ProviderTicker:
        symbol = normalize_symbol(symbol)
        if not is_valid_symbol(symbol):
            raise ProviderError(self.name, f"invalid symbol {symbol!r}")

        payload = await self._get(f"/products/{symbol}/ticker", params={})
        if not isinstance(payload, dict):
            raise ProviderError(self.name, "unexpected ticker payload")

        bid = _positive_float(payload.get("bid"), "bid")
        ask = _positive_float(payload.get("ask"), "ask")
        last = _positive_float(payload.get("price"), "price")
        volume = _optional_float(payload.get("volume"))

        fetched_at = now = utcnow()
        raw_time = payload.get("time")
        if isinstance(raw_time, str):
            try:
                fetched_at = datetime.fromisoformat(
                    raw_time.replace("Z", "+00:00")
                ).astimezone(timezone.utc)
            except ValueError:
                fetched_at = now

        return ProviderTicker(
            bid=bid,
            ask=ask,
            last=last,
            volume_24h=volume,
            fetched_at=fetched_at,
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


def _parse_row(row: object, granularity: int, now: datetime) -> Candle | None:
    if not isinstance(row, list) or len(row) < 6:
        return None
    try:
        timestamp = int(row[0])
        low, high, open_, close, volume = (float(v) for v in row[1:6])
    except (TypeError, ValueError):
        return None
    if not all(math.isfinite(v) for v in (low, high, open_, close, volume)):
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
            is_final=open_time + timedelta(seconds=granularity) <= now,
        )
    except ValueError:
        return None


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _positive_float(value: object, field: str) -> float:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise ProviderError("coinbase", f"missing or invalid {field}") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ProviderError("coinbase", f"missing or invalid {field}")
    return parsed


def _optional_float(value: object) -> float | None:
    try:
        parsed = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if not math.isfinite(parsed) or parsed < 0:
        return None
    return parsed


def _elapsed_ms(started: float) -> int:
    return max(1, int((time.perf_counter() - started) * 1000))
