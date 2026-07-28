from datetime import datetime
from sqlalchemy import String, DateTime, Float, Integer, ForeignKey, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.task import Task


class WorkSession(Base, UUIDPrimaryKeyMixin):
    """
    Records a single focused work interval for a user on a task.
    The Focus Management Agent writes sessions here.
    The Habit & Behavior Analysis Agent reads sessions to detect patterns.
    focus_score: 0.0–10.0 rating of session quality (set by Focus Agent).
    interruptions: count of detected context switches during the session.
    end_time is nullable — a NULL end_time means the session is still active.
    """
    __tablename__ = "work_sessions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    focus_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    interruptions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    user: Mapped["User"] = relationship("User", back_populates="work_sessions")
    task: Mapped["Task"] = relationship("Task", back_populates="work_sessions")

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint(
            "end_time IS NULL OR end_time > start_time",
            name="ck_work_session_time_order",
        ),
        CheckConstraint(
            "focus_score IS NULL OR (focus_score >= 0 AND focus_score <= 10)",
            name="ck_work_session_focus_score",
        ),
        CheckConstraint("interruptions >= 0", name="ck_work_session_interruptions"),
        Index("ix_work_sessions_user_id_start", "user_id", "start_time"),
        Index("ix_work_sessions_task_id_start", "task_id", "start_time"),
        # Partial unique index: enforces at most one active (end_time IS NULL)
        # session per user at the database level, preventing race conditions.
        Index(
            "uq_work_sessions_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where="end_time IS NULL",
        ),
    )

    def __repr__(self) -> str:
        return f"<WorkSession id={self.id} user={self.user_id} task={self.task_id}>"
