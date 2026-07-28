"""
routers/calendar_router.py

Calendar event management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.calendar import (
    CalendarEventCreate, CalendarEventUpdate,
    CalendarEventResponse, CalendarListParams,
)
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.calendar_service import CalendarService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/calendar/events", tags=["Calendar"])


def _svc(db: AsyncSession = Depends(get_db)) -> CalendarService:
    return CalendarService(db)


@router.post(
    "",
    response_model=APIResponse[list[CalendarEventResponse]],
    status_code=status.HTTP_201_CREATED,
    summary="Create a calendar event",
)
async def create_event(
    payload: CalendarEventCreate,
    current_user: User = Depends(get_current_active_user),
    svc: CalendarService = Depends(_svc),
) -> APIResponse[list[CalendarEventResponse]]:
    """
    Create a calendar event. Supports recurring events.

    **Event types:** meeting | personal | deadline | focus_time | break | task_block | class | work_block

    **Recurrence:** none | daily | weekly | monthly
    - Recurring events are expanded up to 90 days ahead
    - Meeting conflicts are rejected; other event types warn but allow overlap

    Returns all created event instances (1 for non-recurring, N for recurring).
    """
    result = await svc.create_event(current_user.id, payload)
    return APIResponse(
        message=f"{len(result)} calendar event(s) created successfully.",
        data=result,
    )


@router.get(
    "",
    response_model=PaginatedResponse[CalendarEventResponse],
    status_code=status.HTTP_200_OK,
    summary="List calendar events",
)
async def list_events(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    event_type: str | None = Query(default=None),
    from_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    to_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    current_user: User = Depends(get_current_active_user),
    svc: CalendarService = Depends(_svc),
) -> PaginatedResponse[CalendarEventResponse]:
    """
    List calendar events for the authenticated user.

    **Filters:** `event_type`, `from_date`, `to_date`
    **Default sort:** ascending by event_start (chronological)
    """
    from datetime import datetime
    params = CalendarListParams(
        page=page,
        page_size=page_size,
        event_type=event_type,
        from_date=datetime.fromisoformat(from_date) if from_date else None,
        to_date=datetime.fromisoformat(to_date) if to_date else None,
        sort_order=sort_order,
    )
    return await svc.list_events(current_user.id, params)


@router.patch(
    "/{event_id}",
    response_model=APIResponse[CalendarEventResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a calendar event",
)
async def update_event(
    event_id: str,
    payload: CalendarEventUpdate,
    current_user: User = Depends(get_current_active_user),
    svc: CalendarService = Depends(_svc),
) -> APIResponse[CalendarEventResponse]:
    """Update a calendar event. Conflict detection runs on time changes."""
    result = await svc.update_event(event_id, current_user.id, payload)
    return APIResponse(message="Calendar event updated.", data=result)


@router.delete(
    "/{event_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a calendar event",
)
async def delete_event(
    event_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: CalendarService = Depends(_svc),
) -> MessageResponse:
    await svc.delete_event(event_id, current_user.id)
    return MessageResponse(message="Calendar event deleted.")
