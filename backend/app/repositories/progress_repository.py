"""
repositories/progress_repository.py

Data access layer for the ProgressLog entity.
"""

from __future__ import annotations

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.progress_log import ProgressLog
from app.core.logging import get_logger

logger = get_logger(__name__)


class ProgressRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_latest_for_task(self, task_id: str) -> ProgressLog | None:
        """Return the most recent progress log for a task."""
        result = await self._db.execute(
            select(ProgressLog)
            .where(ProgressLog.task_id == task_id)
            .order_by(ProgressLog.logged_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def list_for_task(
        self,
        task_id: str,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[ProgressLog], int]:
        count_result = await self._db.execute(
            select(func.count(ProgressLog.id)).where(ProgressLog.task_id == task_id)
        )
        total = count_result.scalar_one()

        items_result = await self._db.execute(
            select(ProgressLog)
            .where(ProgressLog.task_id == task_id)
            .order_by(ProgressLog.logged_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        task_id: str,
        completion_percentage: float,
        notes: str | None,
    ) -> ProgressLog:
        log = ProgressLog(
            task_id=task_id,
            completion_percentage=completion_percentage,
            notes=notes,
        )
        self._db.add(log)
        await self._db.flush()
        await self._db.refresh(log)
        logger.info(
            "Progress logged: task=%s pct=%.1f%%", task_id, completion_percentage
        )
        return log
