"""
analytics_tool.py

Tool interface for productivity analytics and work session data.

Exposes read-only analytics operations to agents.
No business logic — delegates to WorkSessionService and ProgressService.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input Models ──────────────────────────────────────────────────────────────

class GetWorkSessionsInput(ToolInput):
    start_date: str | None = Field(default=None, description="ISO 8601 date")
    end_date: str | None = Field(default=None, description="ISO 8601 date")
    limit: int = Field(default=20, ge=1, le=100)


class GetProgressLogsInput(ToolInput):
    task_id: str = Field(...)
    limit: int = Field(default=10, ge=1, le=50)


class GetProductivitySummaryInput(ToolInput):
    period_days: int = Field(default=7, ge=1, le=90)


# ── Tool Implementations ──────────────────────────────────────────────────────

class GetWorkSessionsTool(BaseTool):
    name = "analytics.get_work_sessions"
    description = "Retrieve work sessions for a user within an optional date range."
    category = "analytics"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.work_session_service import WorkSessionService

        data = GetWorkSessionsInput.model_validate(input_data.model_dump())
        service = WorkSessionService(self._db)

        sessions = await service.get_user_sessions(
            user_id=data.user_id,
            start=datetime.fromisoformat(data.start_date) if data.start_date else None,
            end=datetime.fromisoformat(data.end_date) if data.end_date else None,
            limit=data.limit,
        )
        return ToolResult.ok(data=[s.model_dump() for s in sessions])


class GetProgressLogsTool(BaseTool):
    name = "analytics.get_progress_logs"
    description = "Retrieve progress log entries for a specific task."
    category = "analytics"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.progress_service import ProgressService

        data = GetProgressLogsInput.model_validate(input_data.model_dump())
        service = ProgressService(self._db)

        summary = await service.get_task_progress(
            task_id=str(data.task_id),
            user_id=str(data.user_id),
            limit=data.limit,
        )
        return ToolResult.ok(data=[log.model_dump() for log in summary.logs])


class GetProductivitySummaryTool(BaseTool):
    name = "analytics.get_productivity_summary"
    description = "Get a high-level productivity summary for the user over a recent period."
    category = "analytics"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.work_session_service import WorkSessionService

        data = GetProductivitySummaryInput.model_validate(input_data.model_dump())
        service = WorkSessionService(self._db)

        summary = await service.get_productivity_summary(
            user_id=data.user_id,
            period_days=data.period_days,
        )
        return ToolResult.ok(data=summary)
