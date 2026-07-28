from datetime import datetime
from sqlalchemy import String, Text, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.goal import Goal
    from app.models.schedule import Schedule
    from app.models.agent_log import AgentLog
    from app.models.meeting import Meeting


class Project(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Top-level container for all user work.
    A project owns goals, which own tasks.
    The AI agents operate at the project level as their primary scope.
    """
    __tablename__ = "projects"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(30), default="active", nullable=False
    )  # active | completed | archived | on_hold
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    user: Mapped["User"] = relationship("User", back_populates="projects")
    goals: Mapped[list["Goal"]] = relationship(
        "Goal", back_populates="project", cascade="all, delete-orphan", lazy="select"
    )
    schedules: Mapped[list["Schedule"]] = relationship(
        "Schedule", back_populates="project", cascade="all, delete-orphan", lazy="select"
    )
    agent_logs: Mapped[list["AgentLog"]] = relationship(
        "AgentLog", back_populates="project", cascade="all, delete-orphan", lazy="select"
    )
    meetings: Mapped[list["Meeting"]] = relationship(
        "Meeting", back_populates="project", cascade="all, delete-orphan", lazy="select"
    )

    # ── Indexes ───────────────────────────────────────────────────────────────
    __table_args__ = (
        Index("ix_projects_user_id_status", "user_id", "status"),
        Index("ix_projects_deadline", "deadline"),
    )

    def __repr__(self) -> str:
        return f"<Project id={self.id} title={self.title!r} status={self.status}>"
