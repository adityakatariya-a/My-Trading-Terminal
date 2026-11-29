"""Optional Redis cache with automatic Postgres fallback.

Redis is never required: if ``REDIS_URL`` is unset, unreachable, or errors at
runtime, every call transparently falls back to the Postgres TTL cache so the
market-data engine keeps working.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.services.cache import Cache, CacheHit, PostgresCache

logger = logging.getLogger(__name__)


class RedisCache(Cache):
    def __init__(self, url: str, prefix: str) -> None:
        self._url = url
        self._prefix = prefix
        self._client = None

    async def _connect(self):
        if self._client is None:
            from redis.asyncio import Redis

            self._client = Redis.from_url(
                self._url, encoding="utf-8", decode_responses=True
            )
        return self._client

    async def get(self, key: str) -> CacheHit | None:
        client = await self._connect()
        raw = await client.get(self._prefix + key)
        if raw is None:
            return None
        payload = json.loads(raw)
        created_at = datetime.fromisoformat(payload["_cached_at"])
        age = max(0.0, (datetime.now(timezone.utc) - created_at).total_seconds())
        return CacheHit(payload=payload["data"], age_seconds=age)

    async def set(self, key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        client = await self._connect()
        envelope = {
            "_cached_at": datetime.now(timezone.utc).isoformat(),
            "data": payload,
        }
        await client.set(
            self._prefix + key, json.dumps(envelope), ex=max(1, ttl_seconds)
        )

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None


class FallbackCache(Cache):
    """Try the primary cache; on any failure use the fallback."""

    def __init__(self, primary: Cache, fallback: Cache) -> None:
        self._primary = primary
        self._fallback = fallback

    async def get(self, key: str) -> CacheHit | None:
        try:
            hit = await self._primary.get(key)
            if hit is not None:
                return hit
        except Exception:
            logger.warning("primary cache read failed; using fallback", exc_info=True)
        return await self._fallback.get(key)

    async def set(self, key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        try:
            await self._primary.set(key, payload, ttl_seconds)
        except Exception:
            logger.warning("primary cache write failed; using fallback", exc_info=True)
        await self._fallback.set(key, payload, ttl_seconds)


def build_cache(
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> Cache:
    postgres = PostgresCache(session_factory)
    if not settings.redis_url:
        return postgres
    return FallbackCache(
        RedisCache(settings.redis_url, settings.redis_key_prefix), postgres
    )
