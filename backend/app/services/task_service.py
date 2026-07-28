"""
services/task_service.py

Task management business logic.

Business rules enforced here:
  - Task must belong to a goal whose project is owned by the requesting user
  - Task deadline (end_time) cannot exceed its parent goal's deadline
  - Status transitions follow the defined state machine
  - estimated_hours and actual_hours must be >= 0
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.task_repository import TaskRepository
from app.repositories.goal_repository import GoalRepository
from app.repositories.project_repository import ProjectRepository
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskListParams, VALID_TRANSITIONS
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


class TaskService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo         = TaskRepository(db)
        self._goal_repo    = GoalRepository(db)
        self._project_repo = ProjectRepository(db)

    # ── Ownership Guard ───────────────────────────────────────────────────────

    async def _assert_goal_owned(self, goal_id: str, user_id: str):
        """Verify goal exists and its project belongs to user_id."""
        goal = await self._goal_repo.get_by_id(goal_id)
        if not goal:
            raise NotFoundException("Goal", goal_id)
        project = await self._project_repo.get_by_id_and_user(goal.project_id, user_id)
        if not project:
            raise NotFoundException("Goal", goal_id)
        return goal, project

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_task(
        self, user_id: str, payload: TaskCreate
    ) -> TaskResponse:
        goal, _ = await self._assert_goal_owned(payload.goal_id, user_id)

        # Task end_time must not exceed goal deadline
        if payload.end_time and goal.deadline:
            if payload.end_time > goal.deadline:
                raise ConflictException(
                    f"Task end_time cannot exceed the goal deadline ({goal.deadline.date()})."
                )

        task = await self._repo.create(
            goal_id=payload.goal_id,
            title=payload.title,
            description=payload.description,
            priority=payload.priority,
            estimated_hours=payload.estimated_hours,
            start_time=payload.start_time,
            end_time=payload.end_time,
        )
        return TaskResponse.model_validate(task)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_task(
        self, task_id: str, goal_id: str, user_id: str
    ) -> TaskResponse:
        await self._assert_goal_owned(goal_id, user_id)
        task = await self._repo.get_by_id_and_goal(task_id, goal_id)
        if not task:
            raise NotFoundException("Task", task_id)
        return TaskResponse.model_validate(task)

    async def list_tasks(
        self, goal_id: str, user_id: str, params: TaskListParams
    ) -> PaginatedResponse[TaskResponse]:
        await self._assert_goal_owned(goal_id, user_id)
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_by_goal(
            goal_id=goal_id,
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
            message="Tasks retrieved successfully.",
            items=[TaskResponse.model_validate(t) for t in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_task(
        self, task_id: str, goal_id: str, user_id: str, payload: TaskUpdate
    ) -> TaskResponse:
        goal, _ = await self._assert_goal_owned(goal_id, user_id)
        task = await self._repo.get_by_id_and_goal(task_id, goal_id)
        if not task:
            raise NotFoundException("Task", task_id)

        updates: dict = {}

        if payload.title is not None:
            updates["title"] = payload.title
        if payload.description is not None:
            updates["description"] = payload.description
        if payload.priority is not None:
            updates["priority"] = payload.priority
        if payload.estimated_hours is not None:
            updates["estimated_hours"] = payload.estimated_hours
        if payload.actual_hours is not None:
            updates["actual_hours"] = payload.actual_hours
        if payload.start_time is not None:
            updates["start_time"] = payload.start_time
        if payload.end_time is not None:
            if goal.deadline and payload.end_time > goal.deadline:
                raise ConflictException(
                    f"Task end_time cannot exceed the goal deadline ({goal.deadline.date()})."
                )
            updates["end_time"] = payload.end_time

        # ── Status transition validation ──────────────────────────────────────
        if payload.status is not None:
            current_status = task.status
            allowed = VALID_TRANSITIONS.get(current_status, set())
            if payload.status not in allowed:
                raise ConflictException(
                    f"Cannot transition task from '{current_status}' to '{payload.status}'. "
                    f"Allowed transitions: {sorted(allowed) or 'none (terminal state)'}."
                )
            updates["status"] = payload.status

        updated = await self._repo.update(task_id, updates)
        return TaskResponse.model_validate(updated)

    # ── Agent-Facing Helpers ──────────────────────────────────────────────────

    async def get_tasks_for_user(
        self,
        user_id: str,
        project_id: str | None = None,
        goal_id: str | None = None,
        status: str | None = None,
        limit: int = 50,
    ) -> list[TaskResponse]:
        """Flat task fetch for AI agents — no goal ownership check required."""
        items, _ = await self._repo.list_by_user(
            user_id=user_id,
            project_id=project_id,
            goal_id=goal_id,
            status=status,
            limit=limit,
        )
        return [TaskResponse.model_validate(t) for t in items]

    async def update_task_status(
        self,
        task_id: str,
        user_id: str,
        new_status: str,
    ) -> TaskResponse:
        """Update task status for AI agents — no goal_id required."""
        task = await self._repo.get_by_id_for_user(task_id, user_id)
        if not task:
            raise NotFoundException("Task", task_id)
        updated = await self._repo.update(task_id, {"status": new_status})
        return TaskResponse.model_validate(updated)

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_task(
        self, task_id: str, goal_id: str, user_id: str
    ) -> None:
        await self._assert_goal_owned(goal_id, user_id)
        task = await self._repo.get_by_id_and_goal(task_id, goal_id)
        if not task:
            raise NotFoundException("Task", task_id)
        await self._repo.delete(task_id)
        logger.info("Deleted task id=%s", task_id)
