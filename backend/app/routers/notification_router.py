"""
routers/notification_router.py

Notification management endpoints. All routes require JWT authentication.
"""

from fastapi import APIRouter, Depends, Query, status
from typing import Literal
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.models.user import User
from app.schemas.notification import (
    NotificationResponse, NotificationListParams, NotificationSummary
)
from app.schemas.common import APIResponse, MessageResponse
from app.schemas.pagination import PaginatedResponse
from app.services.notification_service import NotificationService
from app.core.security.dependencies import get_current_active_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


def _svc(db: AsyncSession = Depends(get_db)) -> NotificationService:
    return NotificationService(db)


@router.get(
    "",
    response_model=PaginatedResponse[NotificationResponse],
    status_code=status.HTTP_200_OK,
    summary="List notifications",
)
async def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    is_read: bool | None = Query(default=None, description="Filter by read status"),
    notification_type: str | None = Query(default=None),
    sort_order: Literal["asc", "desc"] = Query(default="desc"),
    current_user: User = Depends(get_current_active_user),
    svc: NotificationService = Depends(_svc),
) -> PaginatedResponse[NotificationResponse]:
    """
    List notifications for the authenticated user.

    **Filters:** `is_read` (true/false), `notification_type`
    **Types:** reminder | deadline_warning | risk_alert | progress_update |
               schedule_change | agent_insight | meeting | system
    """
    params = NotificationListParams(
        page=page,
        page_size=page_size,
        is_read=is_read,
        notification_type=notification_type,
        sort_order=sort_order,
    )
    return await svc.list_notifications(current_user.id, params)


@router.get(
    "/summary",
    response_model=APIResponse[NotificationSummary],
    status_code=status.HTTP_200_OK,
    summary="Get notification summary (unread count)",
)
async def get_summary(
    current_user: User = Depends(get_current_active_user),
    svc: NotificationService = Depends(_svc),
) -> APIResponse[NotificationSummary]:
    """Return total and unread notification counts for the notification bell icon."""
    result = await svc.get_summary(current_user.id)
    return APIResponse(message="Notification summary retrieved.", data=result)


@router.patch(
    "/{notification_id}/read",
    response_model=APIResponse[NotificationResponse],
    status_code=status.HTTP_200_OK,
    summary="Mark a notification as read",
)
async def mark_read(
    notification_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: NotificationService = Depends(_svc),
) -> APIResponse[NotificationResponse]:
    """Mark a single notification as read."""
    result = await svc.mark_read(notification_id, current_user.id)
    return APIResponse(message="Notification marked as read.", data=result)


@router.delete(
    "/{notification_id}",
    response_model=MessageResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a notification",
)
async def delete_notification(
    notification_id: str,
    current_user: User = Depends(get_current_active_user),
    svc: NotificationService = Depends(_svc),
) -> MessageResponse:
    await svc.delete_notification(notification_id, current_user.id)
    return MessageResponse(message="Notification deleted.")
