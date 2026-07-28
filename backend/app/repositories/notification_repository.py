"""
repositories/notification_repository.py

Data access layer for the Notification entity.
"""

from __future__ import annotations

from sqlalchemy import select, update, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.notification import Notification
from app.core.logging import get_logger

logger = get_logger(__name__)


class NotificationRepository:

    def __init__(self, db: AsyncSession) -> None:
        self._db = db

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_by_id(self, notification_id: str) -> Notification | None:
        result = await self._db.execute(
            select(Notification).where(Notification.id == notification_id)
        )
        return result.scalar_one_or_none()

    async def get_by_id_and_user(
        self, notification_id: str, user_id: str
    ) -> Notification | None:
        result = await self._db.execute(
            select(Notification).where(
                and_(
                    Notification.id == notification_id,
                    Notification.user_id == user_id,
                )
            )
        )
        return result.scalar_one_or_none()

    async def count_unread(self, user_id: str) -> int:
        result = await self._db.execute(
            select(func.count(Notification.id)).where(
                and_(
                    Notification.user_id == user_id,
                    Notification.is_read.is_(False),
                )
            )
        )
        return result.scalar_one()

    async def list_for_user(
        self,
        user_id: str,
        *,
        is_read: bool | None = None,
        notification_type: str | None = None,
        sort_order: str = "desc",
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Notification], int]:
        conditions = [Notification.user_id == user_id]

        if is_read is not None:
            conditions.append(Notification.is_read.is_(is_read))
        if notification_type:
            conditions.append(Notification.notification_type == notification_type)

        count_result = await self._db.execute(
            select(func.count(Notification.id)).where(and_(*conditions))
        )
        total = count_result.scalar_one()

        order_expr = (
            Notification.created_at.desc()
            if sort_order == "desc"
            else Notification.created_at.asc()
        )

        items_result = await self._db.execute(
            select(Notification)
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
        message: str,
        notification_type: str,
    ) -> Notification:
        notification = Notification(
            user_id=user_id,
            title=title,
            message=message,
            notification_type=notification_type,
            is_read=False,
        )
        self._db.add(notification)
        await self._db.flush()
        await self._db.refresh(notification)
        return notification

    async def mark_read(self, notification_id: str) -> bool:
        result = await self._db.execute(
            update(Notification)
            .where(Notification.id == notification_id)
            .values(is_read=True)
        )
        await self._db.flush()
        return result.rowcount > 0

    async def delete(self, notification_id: str) -> bool:
        notification = await self.get_by_id(notification_id)
        if not notification:
            return False
        await self._db.delete(notification)
        await self._db.flush()
        return True
