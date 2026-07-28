"""
repositories/calendar_repository.py

Data access layer for the CalendarEvent entity.
Includes overlap detection for conflict checking.
"""

from __future__ import annotations

from datetime import datetime
from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.calendar_event import CalendarEvent
from app.core.logging import get_logger

logger = get_logger(__name__)


class CalendarRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, event_id: str) -> CalendarEvent | None:
        result = await self._db.execute(
            select(CalendarEvent).where(CalendarEvent.id == event_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_user(
        self, event_id: str, user_id: str
    ) -> CalendarEvent | None:
        result = await self._db.execute(
            select(CalendarEvent).where(
                and_(
                    CalendarEvent.id == event_id,
                    CalendarEvent.user_id == user_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def find_overlapping(
        self,
        user_id: str,
        start: datetime,
        end: datetime,
        exclude_id: str | None = None,
    ) -> list[CalendarEvent]:
        """
        Find calendar events that overlap with the given time window.
        Uses the same Allen's interval algebra overlap condition as ScheduleRepository.
        """
        conditions = [
            CalendarEvent.user_id == user_id,
            CalendarEvent.event_start < end,
            CalendarEvent.event_end > start,
        ]
        if exclude_id:
            conditions.append(CalendarEvent.id != exclude_id)

        result = await self._db.execute(
            select(CalendarEvent).where(and_(*conditions))
        )
        return list(result.scalars().all())

    async def list_for_user(
        self,
        user_id: str,
        *,
        event_type: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        sort_order: str = "asc",
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[CalendarEvent], int]:
        conditions = [CalendarEvent.user_id == user_id]

        if event_type:
            conditions.append(CalendarEvent.event_type == event_type)
        if from_date:
            conditions.append(CalendarEvent.event_start >= from_date)
        if to_date:
            conditions.append(CalendarEvent.event_end <= to_date)

        count_result = await self._db.execute(
            select(func.count(CalendarEvent.id)).where(and_(*conditions))
        )
        total = count_result.scalar_one()

        order_expr = (
            CalendarEvent.event_start.asc()
            if sort_order == "asc"
            else CalendarEvent.event_start.desc()
        )

        items_result = await self._db.execute(
            select(CalendarEvent)
            .where(and_(*conditions))
            .order_by(order_expr)
            .offset(offset)
            .limit(limit)
        )
        return list(items_result.scalars().all()), total

    # ── Write ─────────────────────────────────────────────────────────────────

    async def create(
        self,
        user_id: str,
        title: str,
        event_start: datetime,
        event_end: datetime,
        event_type: str,
        recurrence: str,
    ) -> CalendarEvent:
        event = CalendarEvent(
            user_id=user_id,
            title=title,
            event_start=event_start,
            event_end=event_end,
            event_type=event_type,
            recurrence=recurrence,
        )
        self._db.add(event)
        await self._db.flush()
        await self._db.refresh(event)
        logger.info("Created calendar event id=%s user=%s", event.id, user_id)
        return event

    async def update(self, event_id: str, updates: dict) -> CalendarEvent | None:
        if not updates:
            return await self.get_by_id(event_id)
        await self._db.execute(
            update(CalendarEvent).where(CalendarEvent.id == event_id).values(**updates)
        )
        await self._db.flush()
        return await self.get_by_id(event_id)

    async def delete(self, event_id: str) -> bool:
        event = await self.get_by_id(event_id)
        if not event:
            return False
        await self._db.delete(event)
        await self._db.flush()
        return True
