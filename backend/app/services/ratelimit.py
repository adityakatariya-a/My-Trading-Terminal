"""Token-bucket rate limiting for outbound provider calls.

The limiter is shared per provider so concurrent request handlers cannot exceed
an upstream budget. It is deliberately simple and clock-injectable so behaviour
is deterministic in tests.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable


class RateLimitExceeded(Exception):
    def __init__(self, provider: str, retry_after: float) -> None:
        self.provider = provider
        self.retry_after = retry_after
        super().__init__(
            f"{provider} rate limit reached; retry in {retry_after:.1f}s"
        )


@dataclass
class RateLimitState:
    provider: str
    capacity: int
    available: float
    refill_per_second: float
    blocked_until: datetime | None


class RateLimiter:
    """Async token bucket.

    ``rate_per_minute`` is the sustained budget; ``burst`` is the bucket size.
    """

    def __init__(
        self,
        provider: str,
        rate_per_minute: float,
        *,
        burst: int | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if rate_per_minute <= 0:
            raise ValueError("rate_per_minute must be positive")
        self.provider = provider
        self._rate = rate_per_minute / 60.0
        self._capacity = float(burst if burst is not None else max(1, int(rate_per_minute)))
        self._tokens = self._capacity
        self._clock = clock
        self._updated = clock()
        self._lock = asyncio.Lock()
        self._blocked_until: float | None = None

    def _refill(self) -> None:
        now = self._clock()
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(self._capacity, self._tokens + elapsed * self._rate)
        self._updated = now

    async def acquire(self, tokens: float = 1.0) -> None:
        async with self._lock:
            if self._blocked_until is not None:
                remaining = self._blocked_until - self._clock()
                if remaining > 0:
                    raise RateLimitExceeded(self.provider, remaining)
                self._blocked_until = None
            self._refill()
            if self._tokens < tokens:
                deficit = tokens - self._tokens
                wait = deficit / self._rate
                raise RateLimitExceeded(self.provider, wait)
            self._tokens -= tokens

    def block_for(self, seconds: float) -> None:
        self._blocked_until = self._clock() + max(0.0, seconds)

    def snapshot(self) -> RateLimitState:
        self._refill()
        blocked_until = None
        if self._blocked_until is not None:
            remaining = self._blocked_until - self._clock()
            if remaining > 0:
                blocked_until = datetime.fromtimestamp(
                    time.time() + remaining, tz=timezone.utc
                )
        return RateLimitState(
            provider=self.provider,
            capacity=int(self._capacity),
            available=round(self._tokens, 3),
            refill_per_second=round(self._rate, 5),
            blocked_until=blocked_until,
        )
