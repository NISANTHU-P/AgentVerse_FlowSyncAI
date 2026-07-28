"""
services/notification_service.py

Notification management business logic.

Responsibilities:
  - List notifications with filtering and pagination
  - Mark individual notifications as read
  - Delete notifications
  - Provide unread count summary
  - Internal push() method used by other services and agents
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.notification_repository import NotificationRepository
from app.schemas.notification import (
    NotificationCreate, NotificationResponse,
    NotificationListParams, NotificationSummary,
)
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException
from app.core.logging import get_logger

logger = get_logger(__name__)


class NotificationService:

    def __init__(self, db: AsyncSession | NotificationRepository) -> None:
        self._repo = db if isinstance(db, NotificationRepository) else NotificationRepository(db)

    # ── Internal Push (used by other services) ────────────────────────────────

    async def push(
        self,
        user_id,
        title: str,
        message: str,
        notification_type: str,
        priority: str = "normal",
        related_task_id=None,
        related_project_id=None,
    ) -> NotificationResponse:
        """
        Create a notification programmatically.
        Called by ScheduleService, ProgressService, and AI agents.
        Accepts str or UUID for user_id, related_task_id, related_project_id.
        """
        notification = await self._repo.create(
            user_id=str(user_id),
            title=title,
            message=message,
            notification_type=notification_type,
        )
        return NotificationResponse.model_validate(notification)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_user_notifications(
        self,
        user_id,
        unread_only: bool = False,
        limit: int = 10,
    ) -> list[NotificationResponse]:
        """Flat notification fetch for AI agents. Accepts str or UUID for user_id."""
        items, _ = await self._repo.list_for_user(
            user_id=str(user_id),
            is_read=False if unread_only else None,
            limit=limit,
        )
        return [NotificationResponse.model_validate(n) for n in items]

    async def list_notifications(
        self, user_id: str, params: NotificationListParams
    ) -> PaginatedResponse[NotificationResponse]:
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_for_user(
            user_id=user_id,
            is_read=params.is_read,
            notification_type=params.notification_type,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Notifications retrieved successfully.",
            items=[NotificationResponse.model_validate(n) for n in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    async def get_summary(self, user_id: str) -> NotificationSummary:
        _, total = await self._repo.list_for_user(user_id=user_id, limit=0, offset=0)
        unread = await self._repo.count_unread(user_id)
        return NotificationSummary(total=total, unread=unread)

    # ── Mark Read ─────────────────────────────────────────────────────────────

    async def mark_read(self, notification_id, user_id) -> NotificationResponse:
        notification = await self._repo.get_by_id_and_user(str(notification_id), str(user_id))
        if not notification:
            raise NotFoundException("Notification", str(notification_id))
        await self._repo.mark_read(str(notification_id))
        notification.is_read = True
        return NotificationResponse.model_validate(notification)

    # ── Delete ────────────────────────────────────────────────────────────────

    async def delete_notification(
        self, notification_id: str, user_id: str
    ) -> None:
        notification = await self._repo.get_by_id_and_user(notification_id, user_id)
        if not notification:
            raise NotFoundException("Notification", notification_id)
        await self._repo.delete(notification_id)
