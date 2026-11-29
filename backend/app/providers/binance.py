"""Binance market-data adapter (REST).

Endpoint choice matters: ``api.binance.com`` is geo-blocked in some regions and
answers HTTP 451, so the official public market-data host
``data-api.binance.vision`` is tried first, then ``api.binance.us`` and finally
``api.binance.com``. Only public, unauthenticated market-data endpoints are used.

Rate limiting is observed, not guessed: Binance returns ``x-mbx-used-weight-1m``
on every response and this adapter records it so the engine can back off before
the 6000/min IP budget is exhausted.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from app.errors import ProviderError, ProviderUnsupported
from app.providers.base import (
    MarketDataProvider,
    ProviderInstrument,
    ProviderTicker,
    RateLimitSnapshot,
    USD_QUOTES,
    normalize_symbol,
)
from app.schemas import Candle, ProviderState, ProviderStatus
from app.timeutils import utcnow

BINANCE_HOSTS: tuple[str, ...] = (
    "https://data-api.binance.vision",
    "https://api.binance.us",
    "https://api.binance.com",
)

INTERVALS: dict[str, str] = {
    "1m": "1m",
    "3m": "3m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "1d": "1d",
}

INTERVAL_SECONDS: dict[str, int] = {
    "1m": 60,
    "3m": 180,
    "5m": 300,
    "15m": 900,
    "1h": 3600,
    "1d": 86400,
}

# Binance caps a single klines response at 1000 rows.
MAX_KLINES = 1000
INSTRUMENT_TTL = timedelta(minutes=10)


class BinanceProvider(MarketDataProvider):
    name = "binance"
    exchange = "binance"
    supported_timeframes = tuple(INTERVALS)
    stream_urls = (
        "wss://stream.binance.com:9443",
        "wss://stream.binance.us:9443",
    )

    def __init__(
        self,
        *,
        hosts: tuple[str, ...] = BINANCE_HOSTS,
        timeout: float = 8.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._hosts = tuple(host.rstrip("/") for host in hosts)
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "trading-intelligence/0.2"},
        )
        self._instruments: dict[str, ProviderInstrument] = {}
        self._instruments_at: datetime | None = None
        self._lock = asyncio.Lock()
        self._used_weight_1m: int | None = None
        self._retry_after: float | None = None
        self._last_host: str | None = None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    # -- transport ---------------------------------------------------------

    async def _get(
        self, path: str, params: dict[str, Any] | None = None, *, weight: int = 1
    ) -> Any:
        errors: list[str] = []
        for host in self._ordered_hosts():
            url = f"{host}{path}"
            started = time.perf_counter()
            try:
                response = await self._client.get(url, params=params)
            except httpx.HTTPError as exc:
                errors.append(f"{host}: network error {exc}")
                continue
            finally:
                _ = time.perf_counter() - started

            self._record_weight(response)
            status = response.status_code
            if status in (451, 403, 404) and path != "/api/v3/time":
                # Geo-blocked or endpoint unavailable on this host: try the next.
                errors.append(f"{host}: HTTP {status}")
                continue
            if status == 429:
                self._retry_after = _retry_after_seconds(response)
                raise ProviderError(self.name, "rate limited by Binance")
            if status == 418:
                self._retry_after = _retry_after_seconds(response)
                raise ProviderError(self.name, "temporarily banned by Binance")
            if status >= 500:
                errors.append(f"{host}: HTTP {status}")
                continue
            if status >= 400:
                raise ProviderError(
                    self.name, f"HTTP {status}: {_binance_message(response)}"
                )
            try:
                payload = response.json()
            except ValueError as exc:
                raise ProviderError(self.name, "invalid JSON payload") from exc
            self._last_host = host
            return payload

        raise ProviderError(
            self.name, "all hosts failed: " + "; ".join(errors[:3])
        )

    def _ordered_hosts(self) -> tuple[str, ...]:
        if self._last_host is None:
            return self._hosts
        return (self._last_host,) + tuple(
            host for host in self._hosts if host != self._last_host
        )

    def _record_weight(self, response: httpx.Response) -> None:
        raw = response.headers.get("x-mbx-used-weight-1m")
        if raw is None:
            return
        try:
            self._used_weight_1m = int(raw)
        except ValueError:
            return

    def rate_limit_snapshot(self) -> RateLimitSnapshot:
        remaining = (
            max(0, 6000 - self._used_weight_1m)
            if self._used_weight_1m is not None
            else None
        )
        notes: list[str] = []
        if self._retry_after is not None:
            notes.append(f"retry after {self._retry_after:.0f}s")
        if self._last_host:
            notes.append(f"served by {self._last_host}")
        return RateLimitSnapshot(
            provider=self.name,
            used_weight_1m=self._used_weight_1m,
            limit_weight_1m=6000,
            remaining=remaining,
            retry_after_seconds=self._retry_after,
            observed_at=utcnow(),
            notes=notes,
        )

    # -- symbols -----------------------------------------------------------

    def to_exchange_symbol(self, symbol: str) -> str:
        canonical = normalize_symbol(symbol)
        if "-" not in canonical:
            return canonical
        base, _, quote = canonical.partition("-")
        # Binance quotes most pairs in USDT; USD is treated as a USDT proxy and
        # the real quote asset is always reported alongside the data.
        if quote in {"USD", "USDC", "BUSD", "FDUSD", "DAI"}:
            return f"{base}USDT"
        return f"{base}{quote}"

    def to_canonical_symbol(self, exchange_symbol: str) -> str:
        instrument = self._instruments.get(exchange_symbol.upper())
        if instrument is not None:
            return instrument.pair
        return exchange_symbol.upper()

    def pair_assets(self, symbol: str) -> tuple[str, str]:
        canonical = normalize_symbol(symbol)
        native = self.to_exchange_symbol(canonical)
        instrument = self._instruments.get(native)
        if instrument is not None:
            return instrument.base_asset, instrument.quote_asset
        base, _, quote = canonical.partition("-")
        if quote in {"USD", "USDC", "BUSD", "FDUSD", "DAI"}:
            quote = "USDT"
        return base, quote or "USDT"

    async def fetch_instruments(self) -> list[ProviderInstrument]:
        payload = await self._get("/api/v3/exchangeInfo", weight=20)
        symbols = payload.get("symbols") if isinstance(payload, dict) else None
        if not isinstance(symbols, list):
            raise ProviderError(self.name, "unexpected exchangeInfo payload")

        instruments: dict[str, ProviderInstrument] = {}
        for entry in symbols:
            if not isinstance(entry, dict):
                continue
            status = str(entry.get("status", ""))
            quote = str(entry.get("quoteAsset", "")).upper()
            base = str(entry.get("baseAsset", "")).upper()
            native = str(entry.get("symbol", "")).upper()
            if status != "TRADING" or quote not in USD_QUOTES or not base or not native:
                continue
            instruments[native] = ProviderInstrument(
                symbol=native,
                pair=f"{base}-{quote}",
                base_asset=base,
                quote_asset=quote,
                exchange=self.exchange,
                status=status,
                tick_size=_first_filter_float(entry, "PRICE_FILTER", "tickSize"),
                min_notional=_first_filter_float(entry, "NOTIONAL", "minNotional")
                or _first_filter_float(entry, "MIN_NOTIONAL", "minNotional"),
            )
        if not instruments:
            raise ProviderError(self.name, "exchange returned no tradable pairs")
        self._instruments = instruments
        self._instruments_at = utcnow()
        return list(instruments.values())

    async def _ensure_instruments(self) -> None:
        async with self._lock:
            fresh = (
                self._instruments_at is not None
                and utcnow() - self._instruments_at < INSTRUMENT_TTL
            )
            if self._instruments and fresh:
                return
            await self.fetch_instruments()

    async def resolve_symbol(self, symbol: str) -> str:
        """Return the exchange-native symbol, validating it exists and trades."""
        await self._ensure_instruments()
        canonical = normalize_symbol(symbol)
        if "-" not in canonical:
            native = canonical
            if native in self._instruments:
                return native
            raise ProviderError(self.name, f"invalid market symbol {symbol!r}")

        base, _, quote = canonical.partition("-")
        candidates = [f"{base}{quote}"]
        if quote != "USDT":
            candidates.append(f"{base}USDT")
        candidates.extend([f"{base}USDC", f"{base}USD"])
        for candidate in candidates:
            instrument = self._instruments.get(candidate)
            if instrument is not None:
                return candidate
        raise ProviderError(self.name, f"invalid market symbol {symbol!r}")

    # -- market data -------------------------------------------------------

    async def fetch_candles(
        self, symbol: str, timeframe: str, limit: int
    ) -> list[Candle]:
        if timeframe not in INTERVALS:
            raise ProviderUnsupported(
                self.name, f"timeframe {timeframe!r} is not supported"
            )
        native = await self.resolve_symbol(symbol)
        interval = INTERVALS[timeframe]
        requested = max(1, min(int(limit), MAX_KLINES))
        payload = await self._get(
            "/api/v3/klines",
            params={
                "symbol": native,
                "interval": interval,
                "limit": requested,
            },
            weight=2,
        )
        if not isinstance(payload, list) or not payload:
            raise ProviderError(self.name, "no candles returned")

        seconds = INTERVAL_SECONDS[timeframe]
        now = utcnow()
        # Collapse duplicate open times (keep the last observation) so no
        # duplicate bar leaves the adapter; gaps are never filled.
        by_time: dict[datetime, Candle] = {}
        for row in payload:
            candle = _parse_kline(row, seconds, now)
            if candle is not None:
                by_time[candle.open_time] = candle
        if not by_time:
            raise ProviderError(self.name, "no valid candles returned")
        candles = sorted(by_time.values(), key=lambda item: item.open_time)
        return candles[-requested:]

    async def fetch_ticker(self, symbol: str) -> ProviderTicker:
        native = await self.resolve_symbol(symbol)
        payload = await self._get(
            "/api/v3/ticker/24hr", params={"symbol": native}, weight=2
        )
        if not isinstance(payload, dict):
            raise ProviderError(self.name, "unexpected ticker payload")
        try:
            last = float(payload["lastPrice"])
            bid = float(payload.get("bidPrice") or last)
            ask = float(payload.get("askPrice") or last)
            volume = float(payload.get("volume") or 0.0)
            change = float(payload.get("priceChangePercent") or 0.0)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(self.name, "ticker payload missing prices") from exc
        if bid <= 0 or ask <= 0 or ask < bid:
            raise ProviderError(self.name, "impossible bid/ask in ticker")
        return ProviderTicker(
            bid=bid,
            ask=ask,
            last=last,
            volume_24h=volume,
            fetched_at=utcnow(),
            change_24h_pct=change,
        )

    async def fetch_book_ticker(self, symbol: str) -> ProviderTicker:
        """Cheapest best-bid/ask call (weight 2) used for spread tracking."""
        native = await self.resolve_symbol(symbol)
        payload = await self._get(
            "/api/v3/ticker/bookTicker", params={"symbol": native}, weight=2
        )
        if not isinstance(payload, dict):
            raise ProviderError(self.name, "unexpected bookTicker payload")
        try:
            bid = float(payload["bidPrice"])
            ask = float(payload["askPrice"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(self.name, "bookTicker missing bid/ask") from exc
        if bid <= 0 or ask <= 0 or ask < bid:
            raise ProviderError(self.name, "impossible bid/ask in bookTicker")
        return ProviderTicker(
            bid=bid, ask=ask, last=(bid + ask) / 2, volume_24h=None, fetched_at=utcnow()
        )

    async def ping(self) -> ProviderState:
        started = time.perf_counter()
        try:
            await self._get("/api/v3/time", weight=1)
        except ProviderError as exc:
            return ProviderState(
                provider=self.name,
                status=ProviderStatus.ERROR,
                latency_ms=_elapsed_ms(started),
                checked_at=utcnow(),
                error=exc.message,
                supported_timeframes=list(self.supported_timeframes),
            )
        return ProviderState(
            provider=self.name,
            status=ProviderStatus.OK,
            latency_ms=_elapsed_ms(started),
            checked_at=utcnow(),
            error=None,
            supported_timeframes=list(self.supported_timeframes),
        )


def _parse_kline(row: Any, seconds: int, now: datetime) -> Candle | None:
    if not isinstance(row, list) or len(row) < 6:
        return None
    try:
        open_ms = int(row[0])
        close_ms = int(row[6]) if len(row) > 6 else open_ms + seconds * 1000
        open_time = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
        close_time = datetime.fromtimestamp(close_ms / 1000, tz=timezone.utc)
        values = {
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[5]),
        }
    except (TypeError, ValueError, IndexError, OSError):
        return None

    if any(not _finite(value) for value in values.values()):
        return None
    if min(values["open"], values["high"], values["low"], values["close"]) <= 0:
        return None
    if values["high"] < max(values["open"], values["close"]) or values["low"] > min(
        values["open"], values["close"]
    ):
        return None
    if values["high"] < values["low"]:
        return None
    if open_time > now + timedelta(seconds=seconds):
        return None
    try:
        return Candle(
            open_time=open_time,
            open=values["open"],
            high=values["high"],
            low=values["low"],
            close=values["close"],
            volume=values["volume"],
            is_final=close_time <= now,
        )
    except ValueError:
        return None


def _first_filter_float(entry: dict, filter_type: str, key: str) -> float | None:
    for item in entry.get("filters", []) or []:
        if isinstance(item, dict) and item.get("filterType") == filter_type:
            try:
                return float(item[key])
            except (KeyError, TypeError, ValueError):
                return None
    return None


def _binance_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return "unexpected response"
    if isinstance(body, dict) and isinstance(body.get("msg"), str):
        return body["msg"][:200]
    return "unexpected response"


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _finite(value: float) -> bool:
    return value == value and value not in (float("inf"), float("-inf"))


def _elapsed_ms(started: float) -> int:
    return max(1, int((time.perf_counter() - started) * 1000))
