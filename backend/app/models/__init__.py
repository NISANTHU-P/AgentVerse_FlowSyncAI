"""
models/__init__.py

Central model registry for FlowSync AI.

Importing this module guarantees that every SQLAlchemy model is registered
on the shared Base.metadata before Alembic or the engine inspects it.

Usage in alembic/env.py:
    from app.models import Base          # noqa: F401  (triggers all imports)
    target_metadata = Base.metadata
"""

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.user import User
from app.models.project import Project
from app.models.goal import Goal
from app.models.task import Task
from app.models.task_dependency import TaskDependency
from app.models.schedule import Schedule
from app.models.progress_log import ProgressLog
from app.models.work_session import WorkSession
from app.models.notification import Notification
from app.models.productivity_report import ProductivityReport
from app.models.agent_log import AgentLog
from app.models.meeting import Meeting
from app.models.calendar_event import CalendarEvent
from app.models.revoked_token import RevokedToken

__all__ = [
    "Base",
    "TimestampMixin",
    "UUIDPrimaryKeyMixin",
    "User",
    "Project",
    "Goal",
    "Task",
    "TaskDependency",
    "Schedule",
    "ProgressLog",
    "WorkSession",
    "Notification",
    "ProductivityReport",
    "AgentLog",
    "Meeting",
    "CalendarEvent",
    "RevokedToken",
]
