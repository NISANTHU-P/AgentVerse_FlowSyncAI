"""
task_tool.py

Tool interface for task data access.

Exposes task read/update operations to agents.
No business logic — delegates entirely to TaskService.
Agents use this to fetch task context, update status, and log progress.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input Models ──────────────────────────────────────────────────────────────

class GetTasksInput(ToolInput):
    project_id: str | None = Field(default=None)
    goal_id: str | None = Field(default=None)
    status: str | None = Field(default=None)
    limit: int = Field(default=20, ge=1, le=100)


class GetTaskByIdInput(ToolInput):
    task_id: str = Field(...)


class UpdateTaskStatusInput(ToolInput):
    task_id: str = Field(...)
    new_status: str = Field(...)
    reason: str | None = Field(default=None)


class GetTaskDependenciesInput(ToolInput):
    task_id: str = Field(...)


# ── Tool Implementations ──────────────────────────────────────────────────────

class GetTasksTool(BaseTool):
    name = "task.get_tasks"
    description = "Retrieve tasks for a user, optionally filtered by project, goal, or status."
    category = "task"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.task_service import TaskService

        data = GetTasksInput.model_validate(input_data.model_dump())
        service = TaskService(self._db)

        tasks = await service.get_tasks_for_user(
            user_id=str(data.user_id),
            project_id=str(data.project_id) if data.project_id else None,
            goal_id=str(data.goal_id) if data.goal_id else None,
            status=data.status,
            limit=data.limit,
        )
        return ToolResult.ok(data=[t.model_dump() for t in tasks])


class GetTaskByIdTool(BaseTool):
    name = "task.get_by_id"
    description = "Retrieve a single task by its ID."
    category = "task"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.task_service import TaskService

        data = GetTaskByIdInput.model_validate(input_data.model_dump())
        service = TaskService(self._db)

        task = await service.get_task(
            task_id=str(data.task_id),
            goal_id="",
            user_id=str(data.user_id),
        )
        return ToolResult.ok(data=task.model_dump() if task else None)


class UpdateTaskStatusTool(BaseTool):
    name = "task.update_status"
    description = "Update the status of a task (e.g., pending → in_progress → completed)."
    category = "task"
    is_read_only = False
    required_permissions = ["task:write"]

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.task_service import TaskService

        data = UpdateTaskStatusInput.model_validate(input_data.model_dump())
        service = TaskService(self._db)

        updated = await service.update_task_status(
            task_id=str(data.task_id),
            user_id=str(data.user_id),
            new_status=data.new_status,
        )
        return ToolResult.ok(data=updated.model_dump() if updated else None)


class GetTaskDependenciesTool(BaseTool):
    name = "task.get_dependencies"
    description = "Retrieve all dependencies for a task (upstream and downstream)."
    category = "task"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.dependency_service import DependencyService

        data = GetTaskDependenciesInput.model_validate(input_data.model_dump())
        service = DependencyService(self._db)

        deps = await service.get_dependencies(task_id=str(data.task_id))
        return ToolResult.ok(data=deps)
