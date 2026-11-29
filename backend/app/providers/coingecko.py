"""CoinGecko reference-data adapter (aggregator).

CoinGecko is an *aggregator*, not an exchange. It is used only for market
discovery and reference metadata (rank, market cap, canonical id, logo). Its
prices are aggregated and therefore always reported as ``delayed`` — they are
never presented as a tradable tick.

The free tier is aggressively throttled (HTTP 429 with no rate-limit headers),
so this adapter is deliberately conservative: callers must go through the shared
``RateLimiter`` and cache responses for minutes, not seconds.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime

import httpx

from app.errors import ProviderError
from app.schemas import ProviderState, ProviderStatus
from app.timeutils import utcnow

COINGECKO_BASE_URL = "https://api.coingecko.com"


@dataclass(frozen=True)
class CoinReference:
    """Reference metadata for a coin. ``price_usd`` is aggregated, not tradable."""

    coingecko_id: str
    symbol: str
    name: str
    price_usd: float | None
    market_cap_usd: float | None
    market_cap_rank: int | None
    change_24h_pct: float | None
    volume_24h_usd: float | None
    image_url: str | None
    fetched_at: datetime
    data_status: str = "delayed"
    notes: list[str] = field(default_factory=list)


class CoinGeckoProvider:
    name = "coingecko"
    kind = "aggregator"
    exchange = "coingecko"

    def __init__(
        self,
        *,
        base_url: str = COINGECKO_BASE_URL,
        timeout: float = 10.0,
        api_key: str | None = None,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            timeout=timeout,
            headers={"User-Agent": "trading-intelligence/0.2"},
        )
        self._retry_after: float | None = None
        self._last_error: str | None = None

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def _headers(self) -> dict[str, str]:
        if self._api_key:
            return {"x-cg-demo-api-key": self._api_key}
        return {}

    async def _get(self, path: str, params: dict[str, str | int]) -> object:
        try:
            response = await self._client.get(
                f"{self._base_url}{path}", params=params, headers=self._headers()
            )
        except httpx.HTTPError as exc:
            self._last_error = f"network error: {exc}"
            raise ProviderError(self.name, self._last_error) from exc

        if response.status_code == 429:
            self._retry_after = _retry_after_seconds(response)
            self._last_error = "rate limited by CoinGecko"
            raise ProviderError(self.name, self._last_error)
        if response.status_code >= 400:
            self._last_error = f"HTTP {response.status_code}"
            raise ProviderError(self.name, self._last_error)
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError(self.name, "invalid JSON payload") from exc
        self._last_error = None
        return payload

    async def fetch_markets(
        self, *, limit: int = 50, page: int = 1, vs_currency: str = "usd"
    ) -> list[CoinReference]:
        payload = await self._get(
            "/api/v3/coins/markets",
            {
                "vs_currency": vs_currency,
                "order": "market_cap_desc",
                "per_page": max(1, min(limit, 250)),
                "page": max(1, page),
                "sparkline": "false",
                "price_change_percentage": "24h",
            },
        )
        if not isinstance(payload, list):
            raise ProviderError(self.name, "unexpected markets payload")
        fetched_at = utcnow()
        references: list[CoinReference] = []
        for entry in payload:
            if not isinstance(entry, dict):
                continue
            reference = _to_reference(entry, fetched_at)
            if reference is not None:
                references.append(reference)
        if not references:
            raise ProviderError(self.name, "no reference rows returned")
        return references

    async def fetch_coin(self, coingecko_id: str) -> CoinReference:
        payload = await self._get(
            f"/api/v3/coins/{coingecko_id}",
            {
                "localization": "false",
                "tickers": "false",
                "market_data": "true",
                "community_data": "false",
                "developer_data": "false",
            },
        )
        if not isinstance(payload, dict):
            raise ProviderError(self.name, "unexpected coin payload")
        market = payload.get("market_data") or {}
        price = _nested_float(market, "current_price", "usd")
        fetched_at = utcnow()
        return CoinReference(
            coingecko_id=str(payload.get("id") or coingecko_id),
            symbol=str(payload.get("symbol") or "").upper(),
            name=str(payload.get("name") or ""),
            price_usd=price,
            market_cap_usd=_nested_float(market, "market_cap", "usd"),
            market_cap_rank=_to_int(market.get("market_cap_rank")),
            change_24h_pct=_nested_float(
                market, "price_change_percentage_24h", None
            )
            if isinstance(market.get("price_change_percentage_24h"), (int, float))
            else None,
            volume_24h_usd=_nested_float(market, "total_volume", "usd"),
            image_url=(
                (payload.get("image") or {}).get("large")
                if isinstance(payload.get("image"), dict)
                else None
            ),
            fetched_at=fetched_at,
        )

    async def ping(self) -> ProviderState:
        started = time.perf_counter()
        try:
            await self._get("/api/v3/ping", {})
        except ProviderError as exc:
            return ProviderState(
                provider=self.name,
                status=ProviderStatus.ERROR,
                latency_ms=_elapsed_ms(started),
                checked_at=utcnow(),
                error=exc.message,
                supported_timeframes=[],
            )
        return ProviderState(
            provider=self.name,
            status=ProviderStatus.OK,
            latency_ms=_elapsed_ms(started),
            checked_at=utcnow(),
            error=None,
            supported_timeframes=[],
        )

    def rate_limit_snapshot(self) -> dict:
        return {
            "provider": self.name,
            "retry_after_seconds": self._retry_after,
            "last_error": self._last_error,
            "observed_at": utcnow(),
        }


def _to_reference(entry: dict, fetched_at: datetime) -> CoinReference | None:
    coingecko_id = entry.get("id")
    symbol = entry.get("symbol")
    if not isinstance(coingecko_id, str) or not isinstance(symbol, str):
        return None
    return CoinReference(
        coingecko_id=coingecko_id,
        symbol=symbol.upper(),
        name=str(entry.get("name") or symbol.upper()),
        price_usd=_to_float(entry.get("current_price")),
        market_cap_usd=_to_float(entry.get("market_cap")),
        market_cap_rank=_to_int(entry.get("market_cap_rank")),
        change_24h_pct=_to_float(entry.get("price_change_percentage_24h")),
        volume_24h_usd=_to_float(entry.get("total_volume")),
        image_url=entry.get("image") if isinstance(entry.get("image"), str) else None,
        fetched_at=fetched_at,
        notes=["Aggregated price — delayed, not a tradable quote."],
    )


def _to_float(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if number == number else None


def _to_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _nested_float(mapping: dict, key: str, sub: str | None) -> float | None:
    value = mapping.get(key)
    if sub is not None:
        if not isinstance(value, dict):
            return None
        value = value.get(sub)
    return _to_float(value)


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("retry-after")
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _elapsed_ms(started: float) -> int:
    return max(1, int((time.perf_counter() - started) * 1000))
