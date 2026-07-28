"""
repositories/task_repository.py

Data access layer for the Task entity.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task
from app.models.goal import Goal
from app.models.project import Project
from app.core.logging import get_logger

logger = get_logger(__name__)


class TaskRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, task_id: str) -> Task | None:
        result = await self._db.execute(
            select(Task).where(Task.id == task_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_goal(self, task_id: str, goal_id: str) -> Task | None:
        result = await self._db.execute(
            select(Task).where(
                and_(Task.id == task_id, Task.goal_id == goal_id)
            )
        )
        return result.scalar_one_or_none()

    async def get_by_id_for_user(self, task_id: str, user_id: str) -> Task | None:
        """
        Ownership-scoped fetch via goal → project → user join.
        Used when the caller only has task_id and user_id.
        """
        result = await self._db.execute(
            select(Task)
            .join(Goal, Task.goal_id == Goal.id)
            .join(Project, Goal.project_id == Project.id)
            .where(
                and_(
                    Task.id == task_id,
                    Project.user_id == user_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: str,
        *,
        project_id: str | None = None,
        goal_id: str | None = None,
        status: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Task], int]:
        """Cross-goal task fetch scoped to a user via goal → project join."""
        conditions = [Project.user_id == user_id]
        if project_id:
            conditions.append(Goal.project_id == project_id)
        if goal_id:
            conditions.append(Task.goal_id == goal_id)
        if status:
            conditions.append(Task.status == status)

        count_result = await self._db.execute(
            select(func.count(Task.id))
            .join(Goal, Task.goal_id == Goal.id)
            .join(Project, Goal.project_id == Project.id)
            .where(and_(*conditions))
        )
        total = count_result.scalar_one()

        items_result = await self._db.execute(
            select(Task)
            .join(Goal, Task.goal_id == Goal.id)
            .join(Project, Goal.project_id == Project.id)
            .where(and_(*conditions))
            .order_by(Task.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    async def list_by_goal(
        self,
        goal_id: str,
        *,
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Task], int]:
        base_where = [Task.goal_id == goal_id]

        if status:
            base_where.append(Task.status == status)
        if priority:
            base_where.append(Task.priority == priority)
        if search:
            base_where.append(Task.title.ilike(f"%{search.strip()}%"))

        count_result = await self._db.execute(
            select(func.count(Task.id)).where(and_(*base_where))
        )
        total = count_result.scalar_one()

        _SORTABLE = {"created_at", "updated_at", "title", "status", "priority", "start_time", "end_time", "estimated_hours"}
        sort_col = getattr(Task, sort_by if sort_by in _SORTABLE else "created_at")
        order_expr = sort_col.desc() if sort_order == "desc" else sort_col.asc()

        items_result = await self._db.execute(
            select(Task)
            .where(and_(*base_where))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        goal_id: str,
        title: str,
        description: str | None,
        priority: str,
        estimated_hours: float | None,
        start_time: datetime | None,
        end_time: datetime | None,
    ) -> Task:
        task = Task(
            goal_id=goal_id,
            title=title,
            description=description,
            priority=priority,
            estimated_hours=estimated_hours,
            start_time=start_time,
            end_time=end_time,
            status="pending",
        )
        self._db.add(task)
        await self._db.flush()
        await self._db.refresh(task)
        logger.info("Created task id=%s goal=%s", task.id, goal_id)
        return task

    async def update(self, task_id: str, updates: dict) -> Task | None:
        if not updates:
            return await self.get_by_id(task_id)
        await self._db.execute(
            update(Task).where(Task.id == task_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(task_id)

    async def delete(self, task_id: str) -> bool:
        task = await self.get_by_id(task_id)
        if not task:
            return False
        await self._db.delete(task)
        await self._db.flush()
        logger.info("Deleted task id=%s", task_id)
        return True
