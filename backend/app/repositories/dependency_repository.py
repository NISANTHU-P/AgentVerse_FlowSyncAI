"""
repositories/dependency_repository.py

Data access layer for the TaskDependency entity.
Includes graph traversal helpers for circular dependency detection.
"""

from __future__ import annotations

from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task_dependency import TaskDependency
from app.core.logging import get_logger

logger = get_logger(__name__)


class DependencyRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, dep_id: str) -> TaskDependency | None:
        result = await self._db.execute(
            select(TaskDependency).where(TaskDependency.id == dep_id)
        )
        return result.scalar_one_or_none()

    async def get_by_pair(
        self, task_id: str, depends_on_task_id: str
    ) -> TaskDependency | None:
        """Check if a specific dependency edge already exists."""
        result = await self._db.execute(
            select(TaskDependency).where(
                and_(
                    TaskDependency.task_id == task_id,
                    TaskDependency.depends_on_task_id == depends_on_task_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def get_dependencies_of(self, task_id: str) -> list[TaskDependency]:
        """Return all edges where task_id depends on something."""
        result = await self._db.execute(
            select(TaskDependency).where(TaskDependency.task_id == task_id)
        )
        return list(result.scalars().all())

    async def get_dependents_of(self, task_id: str) -> list[TaskDependency]:
        """Return all edges where something depends on task_id."""
        result = await self._db.execute(
            select(TaskDependency).where(
                TaskDependency.depends_on_task_id == task_id
            )
        )
        return list(result.scalars().all())

    async def get_all_upstream_ids(self, task_id: str) -> set[str]:
        """
        BFS traversal: collect all task IDs that task_id transitively depends on.
        Used by circular dependency detection — if task_id appears in the
        upstream set of depends_on_task_id, adding the edge would create a cycle.
        """
        visited: set[str] = set()
        queue: list[str] = [task_id]

        while queue:
            current = queue.pop()
            if current in visited:
                continue
            visited.add(current)
            deps = await self.get_dependencies_of(current)
            for dep in deps:
                if dep.depends_on_task_id not in visited:
                    queue.append(dep.depends_on_task_id)

        visited.discard(task_id)  # Remove the starting node itself
        return visited

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self, task_id: str, depends_on_task_id: str
    ) -> TaskDependency:
        dep = TaskDependency(
            task_id=task_id,
            depends_on_task_id=depends_on_task_id,
        )
        self._db.add(dep)
        await self._db.flush()
        await self._db.refresh(dep)
        logger.info(
            "Created dependency: task=%s depends_on=%s", task_id, depends_on_task_id
        )
        return dep

    async def delete(self, dep_id: str) -> bool:
        dep = await self.get_by_id(dep_id)
        if not dep:
            return False
        await self._db.delete(dep)
        await self._db.flush()
        logger.info("Deleted dependency id=%s", dep_id)
        return True
