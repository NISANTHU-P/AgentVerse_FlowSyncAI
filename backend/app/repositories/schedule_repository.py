"""
repositories/schedule_repository.py

Data access layer for the Schedule entity.
Includes overlap detection query used by conflict checking.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schedule import Schedule
from app.models.project import Project
from app.core.logging import get_logger

logger = get_logger(__name__)


class ScheduleRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, schedule_id: str) -> Schedule | None:
        result = await self._db.execute(
            select(Schedule).where(Schedule.id == schedule_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_for_user(
        self, schedule_id: str, user_id: str
    ) -> Schedule | None:
        """Ownership-scoped fetch via schedule → project → user join."""
        result = await self._db.execute(
            select(Schedule)
            .join(Project, Schedule.project_id == Project.id)
            .where(
                and_(
                    Schedule.id == schedule_id,
                    Project.user_id == user_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def find_overlapping(
        self,
        user_id: str,
        start: datetime,
        end: datetime,
        exclude_id: str | None = None,
    ) -> list[Schedule]:
        """
        Find all scheduled blocks for a user that overlap with [start, end).

        Overlap condition (Allen's interval algebra):
          existing.start < new.end AND existing.end > new.start

        exclude_id: skip this schedule ID (used during updates to ignore self).
        """
        conditions = [
            Project.user_id == user_id,
            Schedule.scheduled_start < end,
            Schedule.scheduled_end > start,
            Schedule.status.in_(["scheduled", "rescheduled"]),
        ]
        if exclude_id:
            conditions.append(Schedule.id != exclude_id)

        result = await self._db.execute(
            select(Schedule)
            .join(Project, Schedule.project_id == Project.id)
            .where(and_(*conditions))
        )
        return list(result.scalars().all())

    async def list_for_user(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        status: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        sort_order: str = "asc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Schedule], int]:
        conditions = [Project.user_id == user_id]

        if project_id:
            conditions.append(Schedule.project_id == project_id)
        if status:
            conditions.append(Schedule.status == status)
        if from_date:
            conditions.append(Schedule.scheduled_start >= from_date)
        if to_date:
            conditions.append(Schedule.scheduled_end <= to_date)

        count_result = await self._db.execute(
            select(func.count(Schedule.id))
            .join(Project, Schedule.project_id == Project.id)
            .where(and_(*conditions))
        )
        total = count_result.scalar_one()

        order_expr = (
            Schedule.scheduled_start.asc()
            if sort_order == "asc"
            else Schedule.scheduled_start.desc()
        )

        items_result = await self._db.execute(
            select(Schedule)
            .join(Project, Schedule.project_id == Project.id)
            .where(and_(*conditions))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        project_id: str,
        task_id: str,
        scheduled_start: datetime,
        scheduled_end: datetime,
    ) -> Schedule:
        schedule = Schedule(
            project_id=project_id,
            task_id=task_id,
            scheduled_start=scheduled_start,
            scheduled_end=scheduled_end,
            status="scheduled",
        )
        self._db.add(schedule)
        await self._db.flush()
        await self._db.refresh(schedule)
        logger.info(
            "Created schedule id=%s task=%s start=%s",
            schedule.id, task_id, scheduled_start,
        )
        return schedule

    async def update(self, schedule_id: str, updates: dict) -> Schedule | None:
        if not updates:
            return await self.get_by_id(schedule_id)
        await self._db.execute(
            update(Schedule).where(Schedule.id == schedule_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(schedule_id)

    async def delete(self, schedule_id: str) -> bool:
        schedule = await self.get_by_id(schedule_id)
        if not schedule:
            return False
        await self._db.delete(schedule)
        await self._db.flush()
        return True
