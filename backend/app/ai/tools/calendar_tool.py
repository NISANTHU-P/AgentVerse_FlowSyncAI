"""
calendar_tool.py

Tool interface for calendar and schedule data access.

Exposes calendar event and schedule read operations to agents.
No business logic — delegates to CalendarService and ScheduleService.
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

class GetCalendarEventsInput(ToolInput):
    start_date: str = Field(..., description="ISO 8601 date string")
    end_date: str = Field(..., description="ISO 8601 date string")
    event_type: str | None = Field(default=None)


class GetSchedulesInput(ToolInput):
    project_id: str | None = Field(default=None)
    start_date: str | None = Field(default=None)
    end_date: str | None = Field(default=None)


class CheckAvailabilityInput(ToolInput):
    start_time: str = Field(..., description="ISO 8601 datetime string")
    end_time: str = Field(..., description="ISO 8601 datetime string")


# ── Tool Implementations ──────────────────────────────────────────────────────

class GetCalendarEventsTool(BaseTool):
    name = "calendar.get_events"
    description = "Retrieve calendar events for a user within a date range."
    category = "calendar"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.calendar_service import CalendarService
        from app.repositories.calendar_repository import CalendarRepository

        data = GetCalendarEventsInput.model_validate(input_data.model_dump())
        service = CalendarService(CalendarRepository(self._db))

        events = await service.get_events_in_range(
            user_id=UUID(data.user_id),
            start=datetime.fromisoformat(data.start_date),
            end=datetime.fromisoformat(data.end_date),
            event_type=data.event_type,
        )
        return ToolResult.ok(data=[e.model_dump() for e in events])


class GetSchedulesTool(BaseTool):
    name = "calendar.get_schedules"
    description = "Retrieve scheduled work blocks for a user, optionally filtered by project."
    category = "calendar"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.schedule_service import ScheduleService
        from app.repositories.schedule_repository import ScheduleRepository

        data = GetSchedulesInput.model_validate(input_data.model_dump())
        service = ScheduleService(ScheduleRepository(self._db))

        schedules = await service.get_user_schedules(
            user_id=UUID(data.user_id),
            project_id=UUID(data.project_id) if data.project_id else None,
        )
        return ToolResult.ok(data=[s.model_dump() for s in schedules])


class CheckAvailabilityTool(BaseTool):
    name = "calendar.check_availability"
    description = "Check whether a user has any conflicting events in a given time window."
    category = "calendar"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.schedule_service import ScheduleService
        from app.repositories.schedule_repository import ScheduleRepository

        data = CheckAvailabilityInput.model_validate(input_data.model_dump())
        service = ScheduleService(ScheduleRepository(self._db))

        conflicts = await service.find_conflicts(
            user_id=UUID(data.user_id),
            start=datetime.fromisoformat(data.start_time),
            end=datetime.fromisoformat(data.end_time),
        )
        return ToolResult.ok(
            data={
                "available": len(conflicts) == 0,
                "conflicts": conflicts,
            }
        )
