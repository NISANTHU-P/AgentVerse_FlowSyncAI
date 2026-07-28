"""
notification_tool.py

Tool interface for sending notifications to users.

Exposes notification push and read operations to agents.
No business logic — delegates to NotificationService.
"""

from __future__ import annotations

from uuid import UUID

from pydantic import Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input Models ──────────────────────────────────────────────────────────────

class SendNotificationInput(ToolInput):
    title: str = Field(..., max_length=200)
    message: str = Field(..., max_length=1000)
    notification_type: str = Field(default="info")
    priority: str = Field(default="normal")
    related_task_id: str | None = Field(default=None)
    related_project_id: str | None = Field(default=None)


class GetNotificationsInput(ToolInput):
    unread_only: bool = Field(default=False)
    limit: int = Field(default=10, ge=1, le=50)


class MarkReadInput(ToolInput):
    notification_id: str = Field(...)


# ── Tool Implementations ──────────────────────────────────────────────────────

class SendNotificationTool(BaseTool):
    name = "notification.send"
    description = "Send a notification to a user from an AI agent."
    category = "notification"
    is_read_only = False
    required_permissions = ["notification:write"]

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.notification_service import NotificationService
        from app.repositories.notification_repository import NotificationRepository

        data = SendNotificationInput.model_validate(input_data.model_dump())
        service = NotificationService(NotificationRepository(self._db))

        notification = await service.push(
            user_id=UUID(data.user_id),
            title=data.title,
            message=data.message,
            notification_type=data.notification_type,
            priority=data.priority,
            related_task_id=UUID(data.related_task_id) if data.related_task_id else None,
            related_project_id=UUID(data.related_project_id) if data.related_project_id else None,
        )
        return ToolResult.ok(data={"notification_id": str(notification.id)})


class GetNotificationsTool(BaseTool):
    name = "notification.get"
    description = "Retrieve recent notifications for a user."
    category = "notification"
    is_read_only = True

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.notification_service import NotificationService
        from app.repositories.notification_repository import NotificationRepository

        data = GetNotificationsInput.model_validate(input_data.model_dump())
        service = NotificationService(NotificationRepository(self._db))

        notifications = await service.get_user_notifications(
            user_id=UUID(data.user_id),
            unread_only=data.unread_only,
            limit=data.limit,
        )
        return ToolResult.ok(data=[n.model_dump() for n in notifications])


class MarkNotificationReadTool(BaseTool):
    name = "notification.mark_read"
    description = "Mark a specific notification as read."
    category = "notification"
    is_read_only = False
    required_permissions = ["notification:write"]

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    async def execute(self, input_data: ToolInput) -> ToolResult:
        from app.services.notification_service import NotificationService
        from app.repositories.notification_repository import NotificationRepository

        data = MarkReadInput.model_validate(input_data.model_dump())
        service = NotificationService(NotificationRepository(self._db))

        await service.mark_read(
            notification_id=UUID(data.notification_id),
            user_id=UUID(data.user_id),
        )
        return ToolResult.ok(data={"marked_read": data.notification_id})
