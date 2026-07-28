from datetime import datetime
from sqlalchemy import String, DateTime, ForeignKey, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.user import User


class CalendarEvent(Base, UUIDPrimaryKeyMixin):
    """
    External or internal calendar events for a user.
    Managed by the Calendar Integration Agent.
    event_type distinguishes the source and nature:
      task_block | meeting | personal | deadline | focus_time | break
    The Smart Scheduler Agent reads this table to avoid scheduling
    task blocks that overlap with existing calendar events.
    """
    __tablename__ = "calendar_events"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    event_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    recurrence: Mapped[str] = mapped_column(String(20), default="none", nullable=False)
    # none | daily | weekly | monthly

    # ── Relationships ─────────────────────────────────────────────────────────
    user: Mapped["User"] = relationship("User", back_populates="calendar_events")

    # ── Constraints & Indexes ─────────────────────────────────────────────────
    __table_args__ = (
        CheckConstraint("event_end > event_start", name="ck_calendar_event_time_order"),
        Index("ix_calendar_events_user_id_start", "user_id", "event_start"),
        Index("ix_calendar_events_user_id_range", "user_id", "event_start", "event_end"),
    )

    def __repr__(self) -> str:
        return f"<CalendarEvent id={self.id} user={self.user_id} type={self.event_type}>"
