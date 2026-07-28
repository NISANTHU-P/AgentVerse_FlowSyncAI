"""
project_tool.py

Tool interface for project and goal data access.

Exposes project/goal read operations to agents.
No business logic — delegates to ProjectService and GoalService.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input Models ──────────────────────────────────────────────────────────────

class GetProjectsInput(ToolInput):
    status: str | None = Field(default=None)
    limit: int = Field(default=10, ge=1, le=50)


class GetProjectByIdInput(ToolInput):
    project_id: str = Field(...)


class GetGoalsInput(ToolInput):
    project_id: str = Field(...)
    status: str | None = Field(default=None)


class GetGoalByIdInput(ToolInput):
    goal_id: str = Field(...)


# ── Tool Implementations ──────────────────────────────────────────────────────

class GetProjectsTool(BaseTool):
    name = "project.get_projects"
    description = "Retrieve all active projects for the current user."
    category = "project"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.project_service import ProjectService

        data = GetProjectsInput.model_validate(input_data.model_dump())
        service = ProjectService(self._db)

        projects = await service.get_user_projects(
            user_id=str(data.user_id),
            status=data.status,
            limit=data.limit,
        )
        return ToolResult.ok(data=[p.model_dump() for p in projects])


class GetProjectByIdTool(BaseTool):
    name = "project.get_by_id"
    description = "Retrieve a single project by its ID."
    category = "project"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.project_service import ProjectService

        data = GetProjectByIdInput.model_validate(input_data.model_dump())
        service = ProjectService(self._db)

        project = await service.get_project(
            project_id=str(data.project_id),
            user_id=str(data.user_id),
        )
        return ToolResult.ok(data=project.model_dump() if project else None)


class GetGoalsTool(BaseTool):
    name = "project.get_goals"
    description = "Retrieve all goals for a project."
    category = "project"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.goal_service import GoalService

        data = GetGoalsInput.model_validate(input_data.model_dump())
        service = GoalService(self._db)

        goals = await service.get_project_goals(
            project_id=str(data.project_id),
            user_id=str(data.user_id),
            status=data.status,
        )
        return ToolResult.ok(data=[g.model_dump() for g in goals])


class GetGoalByIdTool(BaseTool):
    name = "project.get_goal_by_id"
    description = "Retrieve a single goal by its ID."
    category = "project"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.repositories.goal_repository import GoalRepository
        from app.schemas.goal import GoalResponse

        data = GetGoalByIdInput.model_validate(input_data.model_dump())
        repo = GoalRepository(self._db)
        g = await repo.get_by_id(str(data.goal_id))
        return ToolResult.ok(data=GoalResponse.model_validate(g).model_dump() if g else None)
