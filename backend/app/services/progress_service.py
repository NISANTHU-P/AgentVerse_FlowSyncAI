"""
services/progress_service.py

Progress log management business logic.

Business rules:
  - Completion percentage must be 0–100
  - Auto-update task status based on percentage:
      0%        → pending
      1–99%     → in_progress
      100%      → completed
  - Progress logs are append-only (no updates, no deletes)
  - Ownership verified via task → goal → project → user chain
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.progress_repository import ProgressRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.progress import (
    ProgressLogCreate, ProgressLogResponse, TaskProgressSummary
)
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


def _derive_task_status(percentage: float) -> str:
    if percentage == 0.0:
        return "pending"
    if percentage >= 100.0:
        return "completed"
    return "in_progress"


class ProgressService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo      = ProgressRepository(db)
        self._task_repo = TaskRepository(db)

    async def _assert_task_owned(self, task_id: str, user_id: str):
        task = await self._task_repo.get_by_id_for_user(task_id, user_id)
        if not task:
            raise NotFoundException("Task", task_id)
        return task

    # ── Log Progress ──────────────────────────────────────────────────────────

    async def log_progress(
        self, user_id: str, payload: ProgressLogCreate
    ) -> ProgressLogResponse:
        task = await self._assert_task_owned(payload.task_id, user_id)

        if task.status == "cancelled":
            raise ConflictException(
                "Cannot log progress on a cancelled task."
            )

        log = await self._repo.create(
            task_id=payload.task_id,
            completion_percentage=payload.completion_percentage,
            notes=payload.notes,
        )

        # Auto-update task status based on percentage
        new_status = _derive_task_status(payload.completion_percentage)
        if task.status != new_status and task.status != "blocked":
            await self._task_repo.update(task.id, {"status": new_status})
            logger.info(
                "Task %s status auto-updated: %s → %s (%.1f%%)",
                task.id, task.status, new_status, payload.completion_percentage,
            )

        return ProgressLogResponse.model_validate(log)

    # ── Read ──────────────────────────────────────────────────────────────────

    async def get_task_progress(
        self, task_id: str, user_id: str, limit: int = 200
    ) -> TaskProgressSummary:
        await self._assert_task_owned(task_id, user_id)

        logs, total = await self._repo.list_for_task(task_id, limit=limit)

        latest_pct = logs[0].completion_percentage if logs else 0.0
        first_at   = logs[-1].logged_at if logs else None
        last_at    = logs[0].logged_at  if logs else None

        return TaskProgressSummary(
            task_id=task_id,
            latest_percentage=latest_pct,
            log_count=total,
            first_logged_at=first_at,
            last_logged_at=last_at,
            logs=[ProgressLogResponse.model_validate(l) for l in logs],
        )
