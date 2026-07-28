from datetime import datetime
from sqlalchemy import String, Text, DateTime, Float, ForeignKey, Index, CheckConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.goal import Goal
    from app.models.task_dependency import TaskDependency
    from app.models.schedule import Schedule
    from app.models.progress_log import ProgressLog
    from app.models.work_session import WorkSession
    from app.models.agent_log import AgentLog


class Task(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    The atomic unit of work in FlowSync AI.
    Tasks are the primary target for scheduling, tracking, and AI analysis.
    estimated_hours is set by the Time Estimation Agent.
    actual_hours is accumulated from WorkSession records.
    """
    __tablename__ = "tasks"

    goal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("goals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False
    )  # pending | in_progress | completed | blocked | cancelled
    priority: Mapped[str] = mapped_column(
        String(20), default="medium", nullable=False
    )  # low | medium | high | critical
    estimated_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    actual_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    start_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    goal: Mapped["Goal"] = relationship("Goal", back_populates="tasks")

    # Tasks this task depends on (outgoing edges)
    dependencies: Mapped[list["TaskDependency"]] = relationship(
        "TaskDependency",
        foreign_keys="TaskDependency.task_id",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="select",
    )
    # Tasks that depend on this task (incoming edges)
    dependents: Mapped[list["TaskDependency"]] = relationship(
        "TaskDependency",
        foreign_keys="TaskDependency.depends_on_task_id",
        back_populates="depends_on_task",
        cascade="all, delete-orphan",
        lazy="select",
    )
    schedules: Mapped[list["Schedule"]] = relationship(
        "Schedule", back_populates="task", cascade="all, delete-orphan", lazy="select"
    )
    progress_logs: Mapped[list["ProgressLog"]] = relationship(
        "ProgressLog", back_populates="task", cascade="all, delete-orphan", lazy="select"
    )
    work_sessions: Mapped[list["WorkSession"]] = relationship(
        "WorkSession", back_populates="task", cascade="all, delete-orphan", lazy="select"
    )
    agent_logs: Mapped[list["AgentLog"]] = relationship(
        "AgentLog", back_populates="task", cascade="all, delete-orphan", lazy="select"
    )

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint("estimated_hours IS NULL OR estimated_hours >= 0", name="ck_tasks_estimated_hours"),
        CheckConstraint("actual_hours IS NULL OR actual_hours >= 0", name="ck_tasks_actual_hours"),
        CheckConstraint(
            "end_time IS NULL OR start_time IS NULL OR end_time >= start_time",
            name="ck_tasks_time_order",
        ),
        Index("ix_tasks_goal_id_status", "goal_id", "status"),
        Index("ix_tasks_priority_status", "priority", "status"),
        Index("ix_tasks_start_time", "start_time"),
    )

    def __repr__(self) -> str:
        return f"<Task id={self.id} title={self.title!r} status={self.status}>"
