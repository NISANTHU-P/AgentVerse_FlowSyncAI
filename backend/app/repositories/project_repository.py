"""
repositories/project_repository.py

Data access layer for the Project entity.
All SQL lives here. No business logic, no HTTP concerns.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Project
from app.models.goal import Goal
from app.models.task import Task
from app.core.logging import get_logger

logger = get_logger(__name__)


class ProjectRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, project_id: str) -> Project | None:
        result = await self._db.execute(
            select(Project).where(Project.id == project_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_user(self, project_id: str, user_id: str) -> Project | None:
        """Ownership-scoped fetch — returns None if project belongs to another user."""
        result = await self._db.execute(
            select(Project).where(
                and_(Project.id == project_id, Project.user_id == user_id)
            )
        )
        return result.scalar_one_or_none()

    async def list_by_user(
        self,
        user_id: str,
        *,
        status: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Project], int]:
        """
        Returns (items, total_count) for the given filters.
        Archived projects are included — callers filter by status if needed.
        """
        base_where = [Project.user_id == user_id]

        if status:
            base_where.append(Project.status == status)
        if search:
            base_where.append(Project.title.ilike(f"%{search.strip()}%"))

        # Total count query
        count_result = await self._db.execute(
            select(func.count(Project.id)).where(and_(*base_where))
        )
        total = count_result.scalar_one()

        # Sorting — allowlist prevents relationship attributes being used as ORDER BY
        _SORTABLE = {"created_at", "updated_at", "title", "status", "deadline"}
        sort_col = getattr(Project, sort_by if sort_by in _SORTABLE else "created_at")
        order_expr = sort_col.desc() if sort_order == "desc" else sort_col.asc()

        items_result = await self._db.execute(
            select(Project)
            .where(and_(*base_where))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        user_id: str,
        title: str,
        description: str | None,
        deadline: datetime | None,
    ) -> Project:
        project = Project(
            user_id=user_id,
            title=title,
            description=description,
            deadline=deadline,
            status="active",
        )
        self._db.add(project)
        await self._db.flush()
        await self._db.refresh(project)
        logger.info("Created project id=%s user=%s", project.id, user_id)
        return project

    async def update(
        self,
        project_id: str,
        updates: dict,
    ) -> Project | None:
        if not updates:
            return await self.get_by_id(project_id)
        await self._db.execute(
            update(Project).where(Project.id == project_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(project_id)

    async def archive(self, project_id: str) -> bool:
        """
        Soft-delete: set status to 'archived'.
        Also cascades status to all child goals and tasks.
        """
        result = await self._db.execute(
            update(Project)
            .where(Project.id == project_id)
            .values(status="archived")
        )
        if result.rowcount > 0:
            # Archive all goals under this project
            await self._db.execute(
                update(Goal)
                .where(Goal.project_id == project_id)
                .values(status="cancelled")
            )
            # Archive all tasks under this project's goals (subquery)
            goal_ids_subq = select(Goal.id).where(Goal.project_id == project_id).scalar_subquery()
            await self._db.execute(
                update(Task)
                .where(Task.goal_id.in_(goal_ids_subq))
                .values(status="cancelled")
            )
            await self._db.flush()
            logger.info("Archived project id=%s and cascaded to goals/tasks", project_id)
            return True
        return False
