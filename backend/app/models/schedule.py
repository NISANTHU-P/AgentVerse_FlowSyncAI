from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.task import Task


class Schedule(Base, UUIDPrimaryKeyMixin):
    """
    A time-block assigned to a task by the Smart Scheduler Agent.
    A single task can have multiple schedule slots (e.g., split across days).
    project_id is denormalized here for fast project-level calendar queries
    without joining through task → goal → project.
    """
    __tablename__ = "schedules"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    scheduled_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), default="scheduled", nullable=False
    )  # scheduled | completed | skipped | rescheduled

    # ── Relationships ─────────────────────────────────────────────────────────
    project: Mapped["Project"] = relationship("Project", back_populates="schedules")
    task: Mapped["Task"] = relationship("Task", back_populates="schedules")

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint("scheduled_end > scheduled_start", name="ck_schedule_time_order"),
        Index("ix_schedules_project_id_start", "project_id", "scheduled_start"),
        Index("ix_schedules_task_id_status", "task_id", "status"),
        Index("ix_schedules_scheduled_start", "scheduled_start"),
    )

    def __repr__(self) -> str:
        return f"<Schedule id={self.id} task={self.task_id} start={self.scheduled_start}>"
