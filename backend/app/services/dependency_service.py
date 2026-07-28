"""
services/dependency_service.py

Task dependency management business logic.

Business rules enforced here:
  - Both tasks must exist and belong to the same user
  - Self-dependency is rejected
  - Duplicate edges are rejected
  - Circular dependencies are detected via BFS traversal before insertion
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.dependency_repository import DependencyRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.dependency import DependencyCreate, DependencyResponse, DependencyGraphResponse
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


class DependencyService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo      = DependencyRepository(db)
        self._task_repo = TaskRepository(db)

    # ── Ownership Guard ───────────────────────────────────────────────────────

    async def _assert_task_owned(self, task_id: str, user_id: str):
        task = await self._task_repo.get_by_id_for_user(task_id, user_id)
        if not task:
            raise NotFoundException("Task", task_id)
        return task

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_dependency(
        self, user_id: str, payload: DependencyCreate
    ) -> DependencyResponse:
        # Verify both tasks exist and belong to this user
        await self._assert_task_owned(payload.task_id, user_id)
        await self._assert_task_owned(payload.depends_on_task_id, user_id)

        # Reject duplicate edge
        existing = await self._repo.get_by_pair(
            payload.task_id, payload.depends_on_task_id
        )
        if existing:
            raise ConflictException(
                f"Dependency already exists: task '{payload.task_id}' "
                f"already depends on '{payload.depends_on_task_id}'."
            )

        # ── Circular dependency detection (BFS) ───────────────────────────────
        # Adding edge (task_id → depends_on_task_id) creates a cycle if
        # task_id is already reachable from depends_on_task_id.
        upstream_of_dependency = await self._repo.get_all_upstream_ids(
            payload.depends_on_task_id
        )
        if payload.task_id in upstream_of_dependency:
            raise ConflictException(
                f"Adding this dependency would create a circular dependency. "
                f"Task '{payload.depends_on_task_id}' already depends (directly or "
                f"transitively) on task '{payload.task_id}'."
            )

        dep = await self._repo.create(payload.task_id, payload.depends_on_task_id)
        logger.info(
            "Dependency created: task=%s depends_on=%s",
            payload.task_id,
            payload.depends_on_task_id,
        )
        return DependencyResponse.model_validate(dep)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_task_dependency_graph(
        self, task_id: str, user_id: str
    ) -> DependencyGraphResponse:
        """Return both outgoing (dependencies) and incoming (dependents) edges."""
        await self._assert_task_owned(task_id, user_id)

        dependencies = await self._repo.get_dependencies_of(task_id)
        dependents   = await self._repo.get_dependents_of(task_id)

        return DependencyGraphResponse(
            task_id=task_id,
            dependencies=[DependencyResponse.model_validate(d) for d in dependencies],
            dependents=[DependencyResponse.model_validate(d) for d in dependents],
        )

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_dependency(self, dep_id: str, user_id: str) -> None:
        dep = await self._repo.get_by_id(dep_id)
        if not dep:
            raise NotFoundException("Dependency", dep_id)

        # Verify the requesting user owns the task this dependency belongs to
        await self._assert_task_owned(dep.task_id, user_id)

        await self._repo.delete(dep_id)
        logger.info("Deleted dependency id=%s", dep_id)
