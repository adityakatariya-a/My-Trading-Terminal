from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import CacheEntry
from app.timeutils import utcnow



@dataclass(frozen=True)
class CacheHit:
    payload: dict[str, Any]
    age_seconds: float


class Cache(ABC):
    @abstractmethod
    async def get(self, key: str) -> CacheHit | None:
        raise NotImplementedError

    @abstractmethod
    async def set(self, key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        raise NotImplementedError


class PostgresCache(Cache):
    """TTL cache stored in Postgres, since Redis is not available here."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def get(self, key: str) -> CacheHit | None:
        now = utcnow()
        async with self._session_factory() as session:
            row = await session.get(CacheEntry, key)
            if row is None:
                return None
            if row.expires_at <= now:
                await session.execute(delete(CacheEntry).where(CacheEntry.key == key))
                await session.commit()
                return None
            age = max(0.0, (now - row.created_at).total_seconds())
            return CacheHit(payload=row.payload, age_seconds=age)

    async def set(self, key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        now = utcnow()
        stmt = pg_insert(CacheEntry).values(
            key=key,
            payload=payload,
            created_at=now,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[CacheEntry.key],
            set_={
                "payload": stmt.excluded.payload,
                "created_at": stmt.excluded.created_at,
                "expires_at": stmt.excluded.expires_at,
            },
        )
        async with self._session_factory() as session:
            await session.execute(stmt)
            await session.commit()


class InMemoryCache(Cache):
    """Test double with the same semantics as PostgresCache."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[datetime, dict[str, Any], datetime]] = {}

    async def get(self, key: str) -> CacheHit | None:
        item = self._store.get(key)
        if item is None:
            return None
        now = utcnow()
        expires_at, payload, created_at = item
        if expires_at <= now:
            self._store.pop(key, None)
            return None
        return CacheHit(
            payload=payload,
            age_seconds=max(0.0, (now - created_at).total_seconds()),
        )

    async def set(self, key: str, payload: dict[str, Any], ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        now = utcnow()
        self._store[key] = (
            now + timedelta(seconds=ttl_seconds),
            payload,
            now,
        )
