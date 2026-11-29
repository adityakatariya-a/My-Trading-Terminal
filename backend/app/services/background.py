"""Background maintenance tasks (performance metric snapshots)."""

from __future__ import annotations

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import Settings
from app.services.analytics import AnalyticsService

logger = logging.getLogger(__name__)


async def metrics_refresh_loop(
    session_factory: async_sessionmaker[AsyncSession], settings: Settings
) -> None:
    service = AnalyticsService(session_factory, settings)
    while True:
        await asyncio.sleep(settings.metrics_refresh_seconds)
        try:
            for user_id in await service.all_user_ids():
                await service.refresh_metrics(user_id)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.warning("performance metric refresh failed", exc_info=True)
