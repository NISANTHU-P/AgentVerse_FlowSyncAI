"""
services/goal_service.py

Goal management business logic.

Business rules enforced here:
  - Goal must belong to a project owned by the requesting user
  - Goal deadline cannot exceed its parent project's deadline
  - Deleting a goal cancels its tasks (does not hard-delete them)
"""

from __future__ import annotations

from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.goal_repository import GoalRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.goal import GoalCreate, GoalUpdate, GoalResponse, GoalListParams
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ForbiddenException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


class GoalService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo         = GoalRepository(db)
        self._project_repo = ProjectRepository(db)

    # ── Ownership Guard ───────────────────────────────────────────────────────

    async def _assert_project_owned(self, project_id: str, user_id: str):
        project = await self._project_repo.get_by_id_and_user(project_id, user_id)
        if not project:
            raise NotFoundException("Project", project_id)
        return project

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_goal(
        self, user_id: str, payload: GoalCreate
    ) -> GoalResponse:
        project = await self._assert_project_owned(payload.project_id, user_id)

        # Goal deadline must not exceed project deadline
        if payload.deadline and project.deadline:
            if payload.deadline > project.deadline:
                raise ConflictException(
                    "Goal deadline cannot exceed the project deadline "
                    f"({project.deadline.date()})."
                )

        goal = await self._repo.create(
            project_id=payload.project_id,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            deadline=payload.deadline,
        )
        return GoalResponse.model_validate(goal)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_goal(
        self, goal_id: str, project_id: str, user_id: str
    ) -> GoalResponse:
        await self._assert_project_owned(project_id, user_id)
        goal = await self._repo.get_by_id_and_project(goal_id, project_id)
        if not goal:
            raise NotFoundException("Goal", goal_id)
        return GoalResponse.model_validate(goal)

    async def get_project_goals(
        self,
        project_id: str,
        user_id: str,
        status: str | None = None,
    ) -> list:
        """Flat goal fetch for AI agents."""
        await self._assert_project_owned(project_id, user_id)
        items, _ = await self._repo.list_by_project(
            project_id=project_id,
            status=status,
            limit=100,
        )
        return [GoalResponse.model_validate(g) for g in items]

    async def list_goals(
        self, project_id: str, user_id: str, params: GoalListParams
    ) -> PaginatedResponse[GoalResponse]:
        await self._assert_project_owned(project_id, user_id)
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_by_project(
            project_id=project_id,
            status=params.status,
            priority=params.priority,
            search=params.search,
            sort_by=params.sort_by,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Goals retrieved successfully.",
            items=[GoalResponse.model_validate(g) for g in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_goal(
        self, goal_id: str, project_id: str, user_id: str, payload: GoalUpdate
    ) -> GoalResponse:
        project = await self._assert_project_owned(project_id, user_id)
        goal = await self._repo.get_by_id_and_project(goal_id, project_id)
        if not goal:
            raise NotFoundException("Goal", goal_id)

        updates: dict = {}
        if payload.title is not None:
            updates["title"] = payload.title
        if payload.description is not None:
            updates["description"] = payload.description
        if payload.priority is not None:
            updates["priority"] = payload.priority
        if payload.status is not None:
            updates["status"] = payload.status
        if payload.deadline is not None:
            if project.deadline and payload.deadline > project.deadline:
                raise ConflictException(
                    "Goal deadline cannot exceed the project deadline "
                    f"({project.deadline.date()})."
                )
            updates["deadline"] = payload.deadline

        updated = await self._repo.update(goal_id, updates)
        return GoalResponse.model_validate(updated)

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_goal(
        self, goal_id: str, project_id: str, user_id: str
    ) -> None:
        """
        Business rule: deleting a goal cancels its tasks but does NOT delete them.
        Tasks retain their history (work sessions, progress logs) for analytics.
        """
        from app.models.task import Task

        await self._assert_project_owned(project_id, user_id)
        goal = await self._repo.get_by_id_and_project(goal_id, project_id)
        if not goal:
            raise NotFoundException("Goal", goal_id)

        # Cancel all non-terminal tasks in a single bulk UPDATE.
        result = await self._repo._db.execute(
            sa_update(Task)
            .where(
                Task.goal_id == goal_id,
                Task.status.notin_(["completed", "cancelled"]),
            )
            .values(status="cancelled")
        )
        cancelled_count = result.rowcount

        await self._repo.delete(goal_id)
        logger.info("Deleted goal id=%s, cancelled %d tasks", goal_id, cancelled_count)
