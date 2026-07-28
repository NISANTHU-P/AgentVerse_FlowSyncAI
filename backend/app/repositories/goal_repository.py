"""
repositories/goal_repository.py

Data access layer for the Goal entity.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.goal import Goal
from app.core.logging import get_logger

logger = get_logger(__name__)


class GoalRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, goal_id: str) -> Goal | None:
        result = await self._db.execute(
            select(Goal).where(Goal.id == goal_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_project(self, goal_id: str, project_id: str) -> Goal | None:
        result = await self._db.execute(
            select(Goal).where(
                and_(Goal.id == goal_id, Goal.project_id == project_id)
            )
        )
        return result.scalar_one_or_none()

    async def list_by_project(
        self,
        project_id: str,
        *,
        status: str | None = None,
        priority: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Goal], int]:
        base_where = [Goal.project_id == project_id]

        if status:
            base_where.append(Goal.status == status)
        if priority:
            base_where.append(Goal.priority == priority)
        if search:
            base_where.append(Goal.title.ilike(f"%{search.strip()}%"))

        count_result = await self._db.execute(
            select(func.count(Goal.id)).where(and_(*base_where))
        )
        total = count_result.scalar_one()

        _SORTABLE = {"created_at", "updated_at", "title", "status", "priority", "deadline"}
        sort_col = getattr(Goal, sort_by if sort_by in _SORTABLE else "created_at")
        order_expr = sort_col.desc() if sort_order == "desc" else sort_col.asc()

        items_result = await self._db.execute(
            select(Goal)
            .where(and_(*base_where))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        project_id: str,
        title: str,
        description: str | None,
        priority: str,
        deadline: datetime | None,
    ) -> Goal:
        goal = Goal(
            project_id=project_id,
            title=title,
            description=description,
            priority=priority,
            deadline=deadline,
            status="pending",
        )
        self._db.add(goal)
        await self._db.flush()
        await self._db.refresh(goal)
        logger.info("Created goal id=%s project=%s", goal.id, project_id)
        return goal

    async def update(self, goal_id: str, updates: dict) -> Goal | None:
        if not updates:
            return await self.get_by_id(goal_id)
        await self._db.execute(
            update(Goal).where(Goal.id == goal_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(goal_id)

    async def delete(self, goal_id: str) -> bool:
        """
        Hard delete the goal row.
        Tasks are NOT deleted — they become orphaned (goal_id FK is CASCADE
        in the model, but the service layer prevents this by checking first).
        The service must reassign or cancel tasks before calling this.
        """
        goal = await self.get_by_id(goal_id)
        if not goal:
            return False
        await self._db.delete(goal)
        await self._db.flush()
        logger.info("Deleted goal id=%s", goal_id)
        return True
