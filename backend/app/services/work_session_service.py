"""
services/work_session_service.py

Work session management business logic.

Business rules:
  - Only one active session per user at any time
  - Duration is computed from start/end times
  - Focus score is calculated from interruptions if not self-reported
  - Ending a session auto-updates task status to in_progress
"""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.work_session_repository import WorkSessionRepository
from app.repositories.task_repository import TaskRepository
from app.schemas.work_session import (
    WorkSessionStart, WorkSessionEnd,
    WorkSessionResponse, WorkSessionHistoryParams,
)
from app.schemas.pagination import PaginatedResponse
from app.core.exceptions import NotFoundException, ConflictException
from app.core.logging import get_logger

logger = get_logger(__name__)


def _compute_focus_score(
    interruptions: int,
    duration_minutes: float,
    self_reported: float | None,
) -> float:
    """
    Calculate a focus score (0.0–10.0).

    Algorithm:
      - Base score starts at 10.0
      - Each interruption deducts 1.0 point (capped at -5.0)
      - Short sessions (< 25 min) receive a 1.0 penalty (incomplete Pomodoro)
      - If the user self-reports a score, blend it 50/50 with the computed score

    This is a deterministic baseline. The Focus Management Agent will
    replace this with an LLM-enhanced score in Phase 6.
    """
    computed = 10.0 - min(interruptions * 1.0, 5.0)
    if duration_minutes < 25:
        computed = max(0.0, computed - 1.0)

    if self_reported is not None:
        return round((computed + self_reported) / 2, 2)
    return round(computed, 2)


def _build_response(session) -> WorkSessionResponse:
    duration = None
    if session.end_time and session.start_time:
        duration = round(
            (session.end_time - session.start_time).total_seconds() / 60, 2
        )
    resp = WorkSessionResponse.model_validate(session)
    resp.duration_minutes = duration
    return resp


class WorkSessionService:

    def __init__(self, db: AsyncSession) -> None:
        self._repo      = WorkSessionRepository(db)
        self._task_repo = TaskRepository(db)

    async def _assert_task_owned(self, task_id: str, user_id: str):
        task = await self._task_repo.get_by_id_for_user(task_id, user_id)
        if not task:
            raise NotFoundException("Task", task_id)
        return task

    # ── Start Session ─────────────────────────────────────────────────────────

    async def start_session(
        self, user_id: str, payload: WorkSessionStart
    ) -> WorkSessionResponse:
        # Enforce single active session rule
        active = await self._repo.get_active_session(user_id)
        if active:
            raise ConflictException(
                f"You already have an active work session (id={active.id}). "
                "End it before starting a new one."
            )

        task = await self._assert_task_owned(payload.task_id, user_id)

        # Prevent starting a session on a terminal task
        if task.status in ("completed", "cancelled"):
            raise ConflictException(
                f"Cannot start a session on a task with status '{task.status}'."
            )

        now = datetime.now(tz=timezone.utc)
        try:
            session = await self._repo.create(
                user_id=user_id,
                task_id=payload.task_id,
                start_time=now,
            )
        except IntegrityError:
            raise ConflictException(
                "You already have an active work session. "
                "End it before starting a new one."
            )

        # Auto-transition task to in_progress if it was pending
        if task.status == "pending":
            await self._task_repo.update(task.id, {"status": "in_progress"})

        return _build_response(session)

    # ── End Session ───────────────────────────────────────────────────────────

    async def end_session(
        self, user_id: str, payload: WorkSessionEnd
    ) -> WorkSessionResponse:
        active = await self._repo.get_active_session(user_id)
        if not active:
            raise NotFoundException("Active work session", user_id)

        now = datetime.now(tz=timezone.utc)
        duration_minutes = (now - active.start_time).total_seconds() / 60

        focus_score = _compute_focus_score(
            interruptions=payload.interruptions,
            duration_minutes=duration_minutes,
            self_reported=payload.focus_score,
        )

        session = await self._repo.end_session(
            session_id=active.id,
            end_time=now,
            focus_score=focus_score,
            interruptions=payload.interruptions,
        )
        logger.info(
            "Ended session id=%s duration=%.1fmin focus=%.1f",
            active.id, duration_minutes, focus_score,
        )
        return _build_response(session)

    # ── History ───────────────────────────────────────────────────────────────

    async def get_history(
        self, user_id: str, params: WorkSessionHistoryParams
    ) -> PaginatedResponse[WorkSessionResponse]:
        offset = (params.page - 1) * params.page_size
        items, total = await self._repo.list_for_user(
            user_id=user_id,
            task_id=params.task_id,
            from_date=params.from_date,
            to_date=params.to_date,
            sort_order=params.sort_order,
            offset=offset,
            limit=params.page_size,
        )
        total_pages = max(1, -(-total // params.page_size))
        return PaginatedResponse(
            message="Work session history retrieved.",
            items=[_build_response(s) for s in items],
            total=total,
            page=params.page,
            page_size=params.page_size,
            total_pages=total_pages,
        )

    async def get_user_sessions(
        self,
        user_id,
        start: datetime | None = None,
        end: datetime | None = None,
        limit: int = 20,
    ) -> list:
        """Flat session fetch for AI agents."""
        items, _ = await self._repo.list_for_user(
            user_id=str(user_id),
            from_date=start,
            to_date=end,
            limit=limit,
        )
        return [_build_response(s) for s in items]

    async def get_productivity_summary(
        self,
        user_id,
        period_days: int = 7,
    ) -> dict:
        """Aggregate productivity stats for AI agents — computed in the DB."""
        from datetime import timedelta
        from sqlalchemy import select, func, and_
        from app.models.work_session import WorkSession

        end = datetime.now(tz=timezone.utc)
        start = end - timedelta(days=period_days)

        row = await self._repo._db.execute(
            select(
                func.count(WorkSession.id).label("total_sessions"),
                func.coalesce(
                    func.sum(
                        func.extract("epoch", WorkSession.end_time - WorkSession.start_time) / 3600
                    ), 0
                ).label("total_hours"),
                func.coalesce(
                    func.avg(
                        func.extract("epoch", WorkSession.end_time - WorkSession.start_time) / 3600
                    ), 0
                ).label("avg_session_hours"),
                func.coalesce(func.avg(WorkSession.focus_score), 0).label("avg_focus_score"),
            ).where(
                and_(
                    WorkSession.user_id == str(user_id),
                    WorkSession.start_time >= start,
                    WorkSession.start_time <= end,
                    WorkSession.end_time.isnot(None),
                )
            )
        )
        r = row.one()
        return {
            "period_days": period_days,
            "total_sessions": r.total_sessions,
            "total_hours": round(float(r.total_hours), 2),
            "avg_session_hours": round(float(r.avg_session_hours), 2),
            "avg_focus_score": round(float(r.avg_focus_score), 2),
        }
