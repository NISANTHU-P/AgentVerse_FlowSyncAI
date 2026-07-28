from datetime import datetime
from sqlalchemy import String, Text, DateTime, Integer, ForeignKey, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.project import Project


class Meeting(Base, UUIDPrimaryKeyMixin):
    """
    Represents a meeting associated with a project.
    Used by the Team Collaboration Agent and Communication Agent.
    duration is stored in minutes.
    summary is populated post-meeting by the Documentation Agent.
    """
    __tablename__ = "meetings"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    meeting_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration: Mapped[int] = mapped_column(Integer, nullable=False)  # minutes
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ── Relationships ─────────────────────────────────────────────────────────
    project: Mapped["Project"] = relationship("Project", back_populates="meetings")

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint("duration > 0", name="ck_meeting_duration_positive"),
        Index("ix_meetings_project_id_meeting_time", "project_id", "meeting_time"),
    )

    def __repr__(self) -> str:
        return f"<Meeting id={self.id} title={self.title!r} at={self.meeting_time}>"
