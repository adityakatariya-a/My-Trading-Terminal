"""Tests for the outbound token-bucket rate limiter."""

from __future__ import annotations

import pytest

from app.services.ratelimit import RateLimiter, RateLimitExceeded


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


async def test_bucket_exhausts_then_raises():
    clock = FakeClock()
    limiter = RateLimiter("binance", rate_per_minute=60, burst=2, clock=clock)
    await limiter.acquire()
    await limiter.acquire()
    with pytest.raises(RateLimitExceeded) as info:
        await limiter.acquire()
    assert info.value.provider == "binance"
    assert info.value.retry_after > 0


async def test_bucket_refills_over_time():
    clock = FakeClock()
    limiter = RateLimiter("binance", rate_per_minute=60, burst=1, clock=clock)
    await limiter.acquire()
    clock.advance(1.0)  # 60/min => one token per second
    await limiter.acquire()  # should succeed after refill


async def test_block_for_forces_wait():
    clock = FakeClock()
    limiter = RateLimiter("binance", rate_per_minute=60, burst=5, clock=clock)
    limiter.block_for(10)
    with pytest.raises(RateLimitExceeded):
        await limiter.acquire()
    clock.advance(11)
    await limiter.acquire()


async def test_snapshot_reports_state():
    clock = FakeClock()
    limiter = RateLimiter("binance", rate_per_minute=120, burst=4, clock=clock)
    await limiter.acquire()
    snap = limiter.snapshot()
    assert snap.provider == "binance"
    assert snap.capacity == 4
    assert snap.available == pytest.approx(3.0)
    assert snap.blocked_until is None
