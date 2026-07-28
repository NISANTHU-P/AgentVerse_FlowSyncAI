from sqlalchemy import String, Boolean, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin, TimestampMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.notification import Notification
    from app.models.work_session import WorkSession
    from app.models.productivity_report import ProductivityReport
    from app.models.calendar_event import CalendarEvent


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """
    Central identity entity.
    Every piece of user data — projects, sessions, reports — traces back here.
    """
    __tablename__ = "users"

    full_name: Mapped[str] = mapped_column(String(150), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    timezone: Mapped[str] = mapped_column(String(60), default="UTC", nullable=False)

    # ── Relationships ─────────────────────────────────────────────────────────
    projects: Mapped[list["Project"]] = relationship(
        "Project", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    notifications: Mapped[list["Notification"]] = relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    work_sessions: Mapped[list["WorkSession"]] = relationship(
        "WorkSession", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    productivity_reports: Mapped[list["ProductivityReport"]] = relationship(
        "ProductivityReport", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )
    calendar_events: Mapped[list["CalendarEvent"]] = relationship(
        "CalendarEvent", back_populates="user", cascade="all, delete-orphan", lazy="select"
    )

    # ── Composite Indexes ─────────────────────────────────────────────────────
    __table_args__ = (
        Index("ix_users_email_is_active", "email", "is_active"),
    )

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email}>"
