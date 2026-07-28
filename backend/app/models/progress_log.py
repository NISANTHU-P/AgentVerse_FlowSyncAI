from datetime import datetime, timezone
from sqlalchemy import String, Text, Float, DateTime, ForeignKey, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.task import Task


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class ProgressLog(Base, UUIDPrimaryKeyMixin):
    """
    Immutable append-only record of task progress snapshots.
    The Progress Monitoring Agent writes here after each work session.
    completion_percentage is constrained to [0, 100].
    logged_at is separate from created_at — it represents when the
    progress actually occurred, not when the row was inserted.
    """
    __tablename__ = "progress_logs"

    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    completion_percentage: Mapped[float] = mapped_column(Float, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    task: Mapped["Task"] = relationship("Task", back_populates="progress_logs")

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint(
            "completion_percentage >= 0 AND completion_percentage <= 100",
            name="ck_progress_percentage_range",
        ),
        Index("ix_progress_logs_task_id_logged_at", "task_id", "logged_at"),
    )

    def __repr__(self) -> str:
        return f"<ProgressLog task={self.task_id} pct={self.completion_percentage}%>"
