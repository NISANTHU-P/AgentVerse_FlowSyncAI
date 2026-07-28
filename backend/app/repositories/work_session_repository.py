"""
repositories/work_session_repository.py

Data access layer for the WorkSession entity.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.work_session import WorkSession
from app.core.logging import get_logger

logger = get_logger(__name__)


class WorkSessionRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, session_id: str) -> WorkSession | None:
        result = await self._db.execute(
            select(WorkSession).where(WorkSession.id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_active_session(self, user_id: str) -> WorkSession | None:
        """
        Return the currently active (end_time IS NULL) session for a user.
        Only one active session per user is allowed at any time.
        """
        result = await self._db.execute(
            select(WorkSession).where(
                and_(
                    WorkSession.user_id == user_id,
                    WorkSession.end_time.is_(None),
                )
            )
        )
        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: str,
        *,
        task_id: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        sort_order: str = "desc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[WorkSession], int]:
        conditions = [WorkSession.user_id == user_id]

        if task_id:
            conditions.append(WorkSession.task_id == task_id)
        if from_date:
            conditions.append(WorkSession.start_time >= from_date)
        if to_date:
            conditions.append(WorkSession.start_time <= to_date)

        count_result = await self._db.execute(
            select(func.count(WorkSession.id)).where(and_(*conditions))
        )
        total = count_result.scalar_one()

        order_expr = (
            WorkSession.start_time.desc()
            if sort_order == "desc"
            else WorkSession.start_time.asc()
        )

        items_result = await self._db.execute(
            select(WorkSession)
            .where(and_(*conditions))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(self, user_id: str, task_id: str, start_time: datetime) -> WorkSession:
        session = WorkSession(
            user_id=user_id,
            task_id=task_id,
            start_time=start_time,
            interruptions=0,
        )
        self._db.add(session)
        await self._db.flush()
        await self._db.refresh(session)
        logger.info("Started work session id=%s user=%s task=%s", session.id, user_id, task_id)
        return session

    async def end_session(
        self,
        session_id: str,
        end_time: datetime,
        focus_score: float | None,
        interruptions: int,
    ) -> WorkSession | None:
        await self._db.execute(
            update(WorkSession)
            .where(WorkSession.id == session_id)
            .values(
                end_time=end_time,
                focus_score=focus_score,
                interruptions=interruptions,
            )
        )
        await self._db.flush()
        return await self.get_by_id(session_id)
