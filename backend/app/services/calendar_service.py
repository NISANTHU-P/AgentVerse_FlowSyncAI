"""
services/calendar_service.py

Calendar event management business logic.

Business rules:
  - Conflict detection on create and update
  - Recurring events: daily/weekly/monthly expansion up to 90 days
  - Meeting conflicts trigger notifications
"""

from __future__ import annotations

from datetime import datetime, timedelta
from dateutil.relativedelta import relativedelta
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.calendar_repository import CalendarRepository
from app.repositories.notification_repository import NotificationRepository
from app.schemas.calendar import (
    CalendarEventCreate, CalendarEventUpdate,
    CalendarEventResponse, CalendarListParams, CalendarConflict,
)
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)

# Maximum number of recurring event instances to generate
_MAX_RECURRENCE_INSTANCES = 90


class CalendarService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo       = CalendarRepository(db)
        self._notif_repo = NotificationRepository(db)

    # ── Conflict Detection ────────────────────────────────────────────────────

    async def _get_conflicts(
        self,
        user_id: str,
        start: datetime,
        end: datetime,
        exclude_id: str | None = None,
    ) -> list[CalendarConflict]:
        overlapping = await self._repo.find_overlapping(
            user_id, start, end, exclude_id=exclude_id
        )
        return [
            CalendarConflict(
                event_id=e.id,
                event_title=e.title,
                overlap_start=max(start, e.event_start),
                overlap_end=min(end, e.event_end),
            )
            for e in overlapping
        ]

    # ── Recurrence Expansion ──────────────────────────────────────────────────

    def _next_occurrence(
        self, start: datetime, end: datetime, recurrence: str, step: int
    ) -> tuple[datetime, datetime]:
        """Compute the next occurrence of a recurring event."""
        if recurrence == "daily":
            delta = timedelta(days=step)
            return start + delta, end + delta
        if recurrence == "weekly":
            delta = timedelta(weeks=step)
            return start + delta, end + delta
        if recurrence == "monthly":
            return (
                start + relativedelta(months=step),
                end + relativedelta(months=step),
            )
        return start, end

    # ── Create ────────────────────────────────────────────────────────────────

    async def create_event(
        self, user_id: str, payload: CalendarEventCreate
    ) -> list[CalendarEventResponse]:
        """
        Create one or more calendar events.
        For recurring events, generates instances up to 90 days ahead.
        Returns all created event instances.
        """
        conflicts = await self._get_conflicts(
            user_id, payload.event_start, payload.event_end
        )
        if conflicts and payload.event_type == "meeting":
            # Meetings always block — raise on conflict
            raise ConflictException(
                f"Meeting conflicts with '{conflicts[0].event_title}' "
                f"({conflicts[0].overlap_start.strftime('%H:%M')} – "
                f"{conflicts[0].overlap_end.strftime('%H:%M')})."
            )

        created_events: list[CalendarEventResponse] = []
        cutoff = payload.event_start + timedelta(days=_MAX_RECURRENCE_INSTANCES)

        current_start = payload.event_start
        current_end   = payload.event_end
        step = 0

        while current_start <= cutoff:
            event = await self._repo.create(
                user_id=user_id,
                title=payload.title,
                event_start=current_start,
                event_end=current_end,
                event_type=payload.event_type,
                recurrence=payload.recurrence,
            )
            created_events.append(CalendarEventResponse.model_validate(event))

            if payload.recurrence == "none":
                break

            step += 1
            current_start, current_end = self._next_occurrence(
                payload.event_start, payload.event_end, payload.recurrence, step
            )

        logger.info(
            "Created %d calendar event(s) for user=%s type=%s",
            len(created_events), user_id, payload.event_type,
        )
        return created_events

    # ── Read ──────────────────────────────────────────────────────────────────

    async def list_events(
        self, user_id: str, params: CalendarListParams
    ) -> PaginatedResponse[CalendarEventResponse]:
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_for_user(
            user_id=user_id,
            event_type=params.event_type,
            from_date=params.from_date,
            to_date=params.to_date,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Calendar events retrieved successfully.",
            items=[CalendarEventResponse.model_validate(e) for e in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    async def get_events_in_range(
        self,
        user_id,
        start: datetime,
        end: datetime,
        event_type: str | None = None,
    ) -> list:
        """Flat event fetch for AI agents."""
        items, _ = await self._repo.list_for_user(
            user_id=str(user_id),
            event_type=event_type,
            from_date=start,
            to_date=end,
            limit=200,
        )
        return [CalendarEventResponse.model_validate(e) for e in items]

    # ── Update ────────────────────────────────────────────────────────────────

    async def update_event(
        self, event_id: str, user_id: str, payload: CalendarEventUpdate
    ) -> CalendarEventResponse:
        event = await self._repo.get_by_id_and_user(event_id, user_id)
        if not event:
            raise NotFoundException("CalendarEvent", event_id)

        new_start = payload.event_start or event.event_start
        new_end   = payload.event_end   or event.event_end

        if new_end <= new_start:
            raise ConflictException("event_end must be after event_start.")

        conflicts = await self._get_conflicts(
            user_id, new_start, new_end, exclude_id=event_id
        )
        if conflicts and (payload.event_type or event.event_type) == "meeting":
            raise ConflictException(
                f"Updated meeting conflicts with '{conflicts[0].event_title}'."
            )

        updates: dict = {}
        if payload.title:
            updates["title"] = payload.title
        if payload.event_start:
            updates["event_start"] = payload.event_start
        if payload.event_end:
            updates["event_end"] = payload.event_end
        if payload.event_type:
            updates["event_type"] = payload.event_type
        if payload.recurrence:
            updates["recurrence"] = payload.recurrence

        updated = await self._repo.update(event_id, updates)
        return CalendarEventResponse.model_validate(updated)

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_event(self, event_id: str, user_id: str) -> None:
        event = await self._repo.get_by_id_and_user(event_id, user_id)
        if not event:
            raise NotFoundException("CalendarEvent", event_id)
        await self._repo.delete(event_id)
