"""
routers/schedule_router.py

Schedule management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.schedule import (
    ScheduleBlockCreate, ScheduleBlockUpdate,
    ScheduleResponse, ScheduleListParams,
)
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.schedule_service import ScheduleService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/schedule", tags=["Schedule"])


def _svc(db: AsyncSession = Depends(get_db)) -> ScheduleService:
    return ScheduleService(db)


@router.post(
    "/generate",
    response_model=APIResponse[ScheduleResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a schedule block for a task",
)
async def create_schedule_block(
    payload: ScheduleBlockCreate,
    current_user: User = Depends(get_current_active_user),
    svc: ScheduleService = Depends(_svc),
) -> APIResponse[ScheduleResponse]:
    """
    Manually schedule a task into a specific time block.

    - Validates task and project ownership
    - Rejects overlapping blocks for the same user
    - Returns conflict details if a collision is detected
    """
    result = await svc.create_schedule_block(current_user.id, payload)
    return APIResponse(message="Schedule block created successfully.", data=result)


@router.get(
    "",
    response_model=PaginatedResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="List schedule blocks",
)
async def list_schedule_blocks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    project_id: str | None = Query(default=None),
    status: str | None = Query(default=None),
    from_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    to_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    current_user: User = Depends(get_current_active_user),
    svc: ScheduleService = Depends(_svc),
) -> PaginatedResponse[ScheduleResponse]:
    """
    List all schedule blocks for the authenticated user.

    **Filters:** `project_id`, `status`, `from_date`, `to_date`
    **Default sort:** ascending by scheduled_start (chronological order)
    """
    from datetime import datetime
    params = ScheduleListParams(
        page=page,
        page_size=page_size,
        project_id=project_id,
        status=status,
        from_date=datetime.fromisoformat(from_date) if from_date else None,
        to_date=datetime.fromisoformat(to_date) if to_date else None,
        sort_order=sort_order,
    )
    return await svc.list_schedule_blocks(current_user.id, params)


@router.get(
    "/{schedule_id}",
    response_model=APIResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Get a schedule block by ID",
)
async def get_schedule_block(
    schedule_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: ScheduleService = Depends(_svc),
) -> APIResponse[ScheduleResponse]:
    result = await svc.get_schedule_block(schedule_id, current_user.id)
    return APIResponse(message="Schedule block retrieved.", data=result)


@router.patch(
    "/{schedule_id}",
    response_model=APIResponse[ScheduleResponse],
    status_code=status.HTTP_200_OK,
    summary="Update a schedule block",
)
async def update_schedule_block(
    schedule_id: str,
    payload: ScheduleBlockUpdate,
    current_user: User = Depends(get_current_active_user),
    svc: ScheduleService = Depends(_svc),
) -> APIResponse[ScheduleResponse]:
    """
    Reschedule or update the status of a schedule block.
    Conflict detection runs again on time changes.
    A `schedule_change` notification is sent to the user.
    """
    result = await svc.update_schedule_block(schedule_id, current_user.id, payload)
    return APIResponse(message="Schedule block updated.", data=result)


@router.delete(
    "/{schedule_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a schedule block",
)
async def delete_schedule_block(
    schedule_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: ScheduleService = Depends(_svc),
) -> MessageResponse:
    await svc.delete_schedule_block(schedule_id, current_user.id)
    return MessageResponse(message="Schedule block deleted.")
