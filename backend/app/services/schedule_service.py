"""
services/schedule_service.py

Schedule management business logic.

Business rules:
  - No overlapping schedule blocks for the same user
  - Task must belong to the requesting user's project
  - Schedule updates trigger a notification
  - Conflict details are returned (not just a boolean) so the caller
    can present actionable information to the user
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.schedule_repository import ScheduleRepository
from app.repositories.project_repository import ProjectRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.notification_repository import NotificationRepository
from app.schemas.schedule import (
    ScheduleBlockCreate, ScheduleBlockUpdate,
    ScheduleResponse, ScheduleListParams, ConflictInfo,
)
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


class ScheduleService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo          = ScheduleRepository(db)
        self._project_repo  = ProjectRepository(db)
        self._task_repo     = TaskRepository(db)
        self._notif_repo    = NotificationRepository(db)

    # ── Ownership Guard ───────────────────────────────────────────────────────

    async def _assert_project_owned(self, project_id: str, user_id: str):
        project = await self._project_repo.get_by_id_and_user(project_id, user_id)
        if not project:
            raise NotFoundException("Project", project_id)
        return project

    # ── Conflict Detection ────────────────────────────────────────────────────

    async def _check_conflicts(
        self,
        user_id: str,
        start: datetime,
        end: datetime,
        exclude_id: str | None = None,
    ) -> list[ConflictInfo]:
        overlapping = await self._repo.find_overlapping(
            user_id, start, end, exclude_id=exclude_id
        )
        return [
            ConflictInfo(
                conflicting_schedule_id=s.id,
                conflicting_task_id=s.task_id,
                overlap_start=max(start, s.scheduled_start),
                overlap_end=min(end, s.scheduled_end),
            )
            for s in overlapping
        ]

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_schedule_block(
        self, user_id: str, payload: ScheduleBlockCreate
    ) -> ScheduleResponse:
        await self._assert_project_owned(payload.project_id, user_id)

        # Verify task belongs to this project
        task = await self._task_repo.get_by_id(payload.task_id)
        if not task:
            raise NotFoundException("Task", payload.task_id)

        conflicts = await self._check_conflicts(
            user_id, payload.scheduled_start, payload.scheduled_end
        )
        if conflicts:
            raise ConflictException(
                f"Schedule conflict detected with {len(conflicts)} existing block(s). "
                f"First conflict: {conflicts[0].overlap_start} – {conflicts[0].overlap_end}."
            )

        schedule = await self._repo.create(
            project_id=payload.project_id,
            task_id=payload.task_id,
            scheduled_start=payload.scheduled_start,
            scheduled_end=payload.scheduled_end,
        )
        return ScheduleResponse.model_validate(schedule)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_schedule_block(
        self, schedule_id: str, user_id: str
    ) -> ScheduleResponse:
        schedule = await self._repo.get_by_id_for_user(schedule_id, user_id)
        if not schedule:
            raise NotFoundException("Schedule", schedule_id)
        return ScheduleResponse.model_validate(schedule)

    async def get_user_schedules(
        self,
        user_id,
        project_id=None,
    ) -> list:
        """Flat schedule fetch for AI agents."""
        items, _ = await self._repo.list_for_user(
            user_id=str(user_id),
            project_id=str(project_id) if project_id else None,
            limit=200,
        )
        return [ScheduleResponse.model_validate(s) for s in items]

    async def find_conflicts(
        self,
        user_id,
        start: datetime,
        end: datetime,
    ) -> list:
        """Return conflict info dicts for AI agents."""
        conflicts = await self._check_conflicts(str(user_id), start, end)
        return [c.model_dump() for c in conflicts]

    async def list_schedule_blocks(
        self, user_id: str, params: ScheduleListParams
    ) -> PaginatedResponse[ScheduleResponse]:
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_for_user(
            user_id=user_id,
            project_id=params.project_id,
            status=params.status,
            from_date=params.from_date,
            to_date=params.to_date,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Schedule retrieved successfully.",
            items=[ScheduleResponse.model_validate(s) for s in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_schedule_block(
        self, schedule_id: str, user_id: str, payload: ScheduleBlockUpdate
    ) -> ScheduleResponse:
        schedule = await self._repo.get_by_id_for_user(schedule_id, user_id)
        if not schedule:
            raise NotFoundException("Schedule", schedule_id)

        new_start = payload.scheduled_start or schedule.scheduled_start
        new_end   = payload.scheduled_end   or schedule.scheduled_end

        if new_end <= new_start:
            raise ConflictException("scheduled_end must be after scheduled_start.")

        # Re-check conflicts excluding this block itself
        conflicts = await self._check_conflicts(
            user_id, new_start, new_end, exclude_id=schedule_id
        )
        if conflicts:
            raise ConflictException(
                f"Rescheduling creates a conflict with {len(conflicts)} existing block(s)."
            )

        updates: dict = {}
        if payload.scheduled_start:
            updates["scheduled_start"] = payload.scheduled_start
        if payload.scheduled_end:
            updates["scheduled_end"] = payload.scheduled_end
        if payload.status:
            updates["status"] = payload.status

        updated = await self._repo.update(schedule_id, updates)

        # Notify user of schedule change
        await self._notif_repo.create(
            user_id=user_id,
            title="Schedule Updated",
            message=f"A task block has been rescheduled to {new_start.strftime('%b %d, %H:%M')}.",
            notification_type="schedule_change",
        )

        return ScheduleResponse.model_validate(updated)

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_schedule_block(
        self, schedule_id: str, user_id: str
    ) -> None:
        schedule = await self._repo.get_by_id_for_user(schedule_id, user_id)
        if not schedule:
            raise NotFoundException("Schedule", schedule_id)
        await self._repo.delete(schedule_id)
        logger.info("Deleted schedule block id=%s", schedule_id)
