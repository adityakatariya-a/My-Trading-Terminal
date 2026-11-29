"""Live price streaming with automatic reconnection and health tracking.

A single background task maintains a WebSocket to the exchange's combined
stream. On any disconnect — network error, exchange close, geo-block or a
silent feed — it reconnects with exponential backoff and jitter, failing over to
the next documented stream host when one rejects the connection.

Ticks are fanned out to in-process subscribers (SSE / WebSocket handlers) and
mirrored into the cache so a REST reader sees the same latest price.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Protocol

from app.config import DEFAULT_WATCHLIST, Settings
from app.providers.base import MarketDataProvider, normalize_symbol
from app.schemas import ConnectionHealthRead, StreamTickRead
from app.services.cache import Cache
from app.timeutils import utcnow

logger = logging.getLogger(__name__)

IDLE_TIMEOUT_SECONDS = 20.0
STALE_TICK_SECONDS = 10.0


@dataclass(frozen=True)
class StreamTick:
    symbol: str
    exchange: str
    exchange_symbol: str
    bid: float
    ask: float
    last: float
    spread_bps: float
    event_time: datetime
    received_at: datetime

    @property
    def data_status(self) -> str:
        age = (self.received_at - self.event_time).total_seconds()
        return "live" if age <= STALE_TICK_SECONDS else "delayed"

    def to_schema(self) -> StreamTickRead:
        return StreamTickRead(
            symbol=self.symbol,
            exchange=self.exchange,
            bid=self.bid,
            ask=self.ask,
            last=self.last,
            spread_bps=self.spread_bps,
            event_time=self.event_time,
            received_at=self.received_at,
            data_status=self.data_status,
        )

    def to_dict(self) -> dict[str, Any]:
        return self.to_schema().model_dump(mode="json")


class StreamConnection(Protocol):
    async def recv(self) -> str | bytes: ...

    async def close(self) -> None: ...


Connector = Callable[[str], Any]


class _GeoBlocked(Exception):
    pass


class StreamManager:
    def __init__(
        self,
        *,
        settings: Settings,
        providers: Sequence[MarketDataProvider],
        cache: Cache | None = None,
        connector: Connector | None = None,
        idle_timeout: float = IDLE_TIMEOUT_SECONDS,
        backoff_base: float = 1.0,
        backoff_max: float = 30.0,
    ) -> None:
        self._settings = settings
        self._cache = cache
        self._connector = connector
        self._idle_timeout = idle_timeout
        self._backoff_base = backoff_base
        self._backoff_max = backoff_max

        stream_provider = next((p for p in providers if p.stream_urls), None)
        self._exchange = stream_provider.exchange if stream_provider else ""
        self._urls = stream_provider.stream_urls if stream_provider else ()
        self._provider = stream_provider
        self._symbols = [
            normalize_symbol(s) for s in (settings.stream_symbols or DEFAULT_WATCHLIST)
        ]

        self._task: asyncio.Task | None = None
        self._stopped = False
        self._status = "disabled" if not self._urls else "connecting"
        self._url: str | None = None
        self._last_message_at: datetime | None = None
        self._reconnects = 0
        self._messages = 0
        self._errors = 0
        self._last_error: str | None = None
        self._latest: dict[str, StreamTick] = {}
        self._subscribers: set[asyncio.Queue] = set()
        self._partial: dict[str, dict[str, Any]] = {}
        self._last_cache_at: dict[str, float] = {}

    # -- lifecycle ---------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return bool(self._urls) and not self._stopped

    @property
    def symbols(self) -> list[str]:
        return list(self._symbols)

    def start(self) -> None:
        if not self._urls:
            self._status = "disabled"
            return
        if self._task is not None and not self._task.done():
            return
        self._stopped = False
        self._status = "connecting"
        self._task = asyncio.create_task(self._run(), name="market-stream")

    async def stop(self) -> None:
        self._stopped = True
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except (asyncio.CancelledError, Exception):
                pass
            self._task = None
        self._status = "disabled"

    # -- subscription ------------------------------------------------------

    @asynccontextmanager
    async def subscribe(self, maxsize: int = 100) -> AsyncIterator[asyncio.Queue]:
        queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self._subscribers.add(queue)
        try:
            yield queue
        finally:
            self._subscribers.discard(queue)

    def latest(self, symbol: str) -> StreamTick | None:
        return self._latest.get(normalize_symbol(symbol))

    def latest_all(self) -> list[StreamTick]:
        return [self._latest[s] for s in self._symbols if s in self._latest]

    def health(self) -> ConnectionHealthRead:
        age = None
        if self._last_message_at is not None:
            age = max(0.0, (utcnow() - self._last_message_at).total_seconds())
        return ConnectionHealthRead(
            provider=self._exchange or "stream",
            kind="websocket",
            status=self._status,  # type: ignore[arg-type]
            connected=self._status == "connected",
            url=self._url,
            last_message_at=self._last_message_at,
            last_message_age_seconds=round(age, 3) if age is not None else None,
            reconnects=self._reconnects,
            messages=self._messages,
            errors=self._errors,
            last_error=self._last_error,
        )

    # -- connection loop ---------------------------------------------------

    def _stream_names(self) -> list[str]:
        names: list[str] = []
        for symbol in self._symbols:
            native = (
                self._provider.to_exchange_symbol(symbol)
                if self._provider is not None
                else symbol.replace("-", "").lower()
            )
            native = native.lower()
            names.append(f"{native}@bookTicker")
            names.append(f"{native}@miniTicker")
        return names

    def _stream_url(self, base: str) -> str:
        return f"{base.rstrip('/')}/stream?streams={'/'.join(self._stream_names())}"

    async def _connect(self, url: str) -> StreamConnection:
        if self._connector is not None:
            return self._connector(url)
        import websockets

        return await websockets.connect(
            url,
            open_timeout=10,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=20,
            max_queue=256,
        )

    async def _run(self) -> None:
        backoff = self._backoff_base
        while not self._stopped:
            moved_host = False
            for base in self._urls:
                if self._stopped:
                    return
                url = self._stream_url(base)
                self._url = url
                self._status = "connecting"
                try:
                    connection = await self._connect(url)
                except Exception as exc:  # noqa: BLE001 - classified below
                    self._record_error(exc)
                    if _is_geo_block(exc):
                        moved_host = True
                        continue
                    break

                self._status = "connected"
                self._last_error = None
                try:
                    await self._consume(connection)
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001
                    self._record_error(exc)
                    if _is_geo_block(exc):
                        moved_host = True
                finally:
                    try:
                        await connection.close()
                    except Exception:  # noqa: BLE001
                        pass
                    if not self._stopped:
                        self._status = "disconnected"
                if moved_host:
                    continue
                break

            if self._stopped:
                return
            self._reconnects += 1
            delay = backoff if not moved_host else min(backoff, 1.0)
            delay += random.uniform(0, delay * 0.25)
            self._status = "connecting"
            logger.info(
                "market stream reconnecting in %.1fs (attempt %d)", delay, self._reconnects
            )
            await asyncio.sleep(delay)
            backoff = min(self._backoff_max, backoff * 2)

    async def _consume(self, connection: StreamConnection) -> None:
        while not self._stopped:
            try:
                raw = await asyncio.wait_for(
                    connection.recv(), timeout=self._idle_timeout
                )
            except asyncio.TimeoutError as exc:
                raise TimeoutError(
                    f"no stream message for {self._idle_timeout:.0f}s"
                ) from exc
            self._messages += 1
            self._last_message_at = utcnow()
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8", errors="replace")
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            self._handle_message(message)

    def _handle_message(self, message: dict[str, Any]) -> None:
        stream = message.get("stream") or ""
        data = message.get("data")
        if not isinstance(data, dict):
            return
        native = str(data.get("s") or "").upper()
        if not native:
            return
        canonical = self._canonical(native)
        if canonical is None:
            return

        state = self._partial.setdefault(native, {})
        event_time = _event_time(data)

        if stream.endswith("@bookTicker"):
            bid = _to_float(data.get("b"))
            ask = _to_float(data.get("a"))
            if bid is None or ask is None or bid <= 0 or ask < bid:
                return
            state["bid"] = bid
            state["ask"] = ask
            state["event_time"] = event_time
        elif stream.endswith("@miniTicker"):
            close = _to_float(data.get("c"))
            if close is not None and close > 0:
                state["last"] = close
                state["event_time"] = event_time
        else:
            return

        bid = state.get("bid")
        ask = state.get("ask")
        if bid is None or ask is None:
            return
        last = state.get("last") or (bid + ask) / 2
        mid = (bid + ask) / 2
        if mid <= 0:
            return
        spread_bps = round((ask - bid) / mid * 10_000, 4)
        tick = StreamTick(
            symbol=canonical,
            exchange=self._exchange or "binance",
            exchange_symbol=native,
            bid=bid,
            ask=ask,
            last=last,
            spread_bps=spread_bps,
            event_time=state.get("event_time") or event_time,
            received_at=utcnow(),
        )
        self._latest[canonical] = tick
        self._publish(tick)
        if self._cache is not None:
            now = asyncio.get_running_loop().time()
            if now - self._last_cache_at.get(canonical, 0.0) >= 1.0:
                self._last_cache_at[canonical] = now
                asyncio.create_task(self._cache_tick(tick))

    async def _cache_tick(self, tick: StreamTick) -> None:
        try:
            await self._cache.set(f"tick:{tick.symbol}", tick.to_dict(), 30)
        except Exception:  # noqa: BLE001 - cache is best effort
            logger.debug("tick cache write failed", exc_info=True)

    def _publish(self, tick: StreamTick) -> None:
        payload = tick.to_dict()
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(payload)
            except asyncio.QueueFull:
                # Slow consumer: drop the tick rather than block the feed.
                continue

    def _canonical(self, native: str) -> str | None:
        native = native.upper()
        # Prefer the configured watchlist so ticks land under the canonical
        # ``BASE-QUOTE`` symbol the rest of the app uses, even before the
        # instrument catalogue has been loaded.
        if self._provider is not None:
            for symbol in self._symbols:
                try:
                    if self._provider.to_exchange_symbol(symbol).upper() == native:
                        return symbol
                except Exception:  # noqa: BLE001
                    continue
        for symbol in self._symbols:
            if symbol.replace("-", "") == native:
                return symbol
        if self._provider is not None:
            try:
                canonical = self._provider.to_canonical_symbol(native)
            except Exception:  # noqa: BLE001
                canonical = None
            if canonical and canonical != native:
                return canonical
        return None

    def _record_error(self, exc: Exception) -> None:
        self._errors += 1
        self._last_error = f"{type(exc).__name__}: {exc}"[:300]
        if self._status == "connected":
            self._status = "error"
        logger.warning("market stream error: %s", self._last_error)


def _is_geo_block(exc: Exception) -> bool:
    text = str(exc)
    return any(token in text for token in ("451", "403", "404", "Forbidden"))


def _to_float(value: object) -> float | None:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number != number or number in (float("inf"), float("-inf")):
        return None
    return number


def _event_time(data: dict[str, Any]) -> datetime:
    raw = data.get("E")
    try:
        millis = int(raw)  # type: ignore[arg-type]
        return datetime.fromtimestamp(millis / 1000, tz=timezone.utc)
    except (TypeError, ValueError, OSError):
        return utcnow()


__all__ = ["StreamManager", "StreamTick", "STALE_TICK_SECONDS"]
