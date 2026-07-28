"""
routers/work_session_router.py

Work session management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.work_session import (
    WorkSessionStart, WorkSessionEnd,
    WorkSessionResponse, WorkSessionHistoryParams,
)
from app.schemas.common import APIResponse
from app.schemas.pagination import PaginatedResponse
from app.services.work_session_service import WorkSessionService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/work-session", tags=["Work Sessions"])


def _svc(db: AsyncSession = Depends(get_db)) -> WorkSessionService:
    return WorkSessionService(db)


@router.post(
    "/start",
    response_model=APIResponse[WorkSessionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Start a work session",
)
async def start_session(
    payload: WorkSessionStart,
    current_user: User = Depends(get_current_active_user),
    svc: WorkSessionService = Depends(_svc),
) -> APIResponse[WorkSessionResponse]:
    """
    Start a focused work session on a task.

    **Rules:**
    - Only one active session per user at a time
    - Task must be owned by the authenticated user
    - Task must not be in `completed` or `cancelled` status
    - Task status is automatically set to `in_progress` if it was `pending`
    """
    result = await svc.start_session(current_user.id, payload)
    return APIResponse(message="Work session started.", data=result)


@router.post(
    "/end",
    response_model=APIResponse[WorkSessionResponse],
    status_code=status.HTTP_200_OK,
    summary="End the active work session",
)
async def end_session(
    payload: WorkSessionEnd,
    current_user: User = Depends(get_current_active_user),
    svc: WorkSessionService = Depends(_svc),
) -> APIResponse[WorkSessionResponse]:
    """
    End the currently active work session.

    **Focus score calculation:**
    - Base score: 10.0
    - Each interruption deducts 1.0 (max deduction: 5.0)
    - Sessions under 25 minutes receive a 1.0 penalty
    - If `focus_score` is self-reported, it is blended 50/50 with the computed score

    Returns the completed session with `duration_minutes` computed.
    """
    result = await svc.end_session(current_user.id, payload)
    return APIResponse(message="Work session ended.", data=result)


@router.get(
    "/history",
    response_model=PaginatedResponse[WorkSessionResponse],
    status_code=status.HTTP_200_OK,
    summary="Get work session history",
)
async def get_history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    task_id: str | None = Query(default=None),
    from_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    to_date: str | None = Query(default=None, description="ISO 8601 datetime"),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    current_user: User = Depends(get_current_active_user),
    svc: WorkSessionService = Depends(_svc),
) -> PaginatedResponse[WorkSessionResponse]:
    """
    Retrieve paginated work session history.

    **Filters:** `task_id`, `from_date`, `to_date`
    **Default sort:** most recent first
    """
    from datetime import datetime
    params = WorkSessionHistoryParams(
        page=page,
        page_size=page_size,
        task_id=task_id,
        from_date=datetime.fromisoformat(from_date) if from_date else None,
        to_date=datetime.fromisoformat(to_date) if to_date else None,
        sort_order=sort_order,
    )
    return await svc.get_history(current_user.id, params)
