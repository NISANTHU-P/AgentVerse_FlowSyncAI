from datetime import datetime, timezone
from sqlalchemy import String, Text, Float, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.project import Project
    from app.models.task import Task


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class AgentLog(Base, UUIDPrimaryKeyMixin):
    """
    Immutable audit trail for every AI agent execution.
    Every one of the 20 agents writes a row here on each invocation.
    This table powers:
      - Debugging agent failures
      - Measuring agent performance over time
      - Feeding the Reflection & Recommendation Agent
      - Providing explainability to the user

    agent_name maps directly to AgentName enum in utils/constants.py.
    project_id and task_id are both nullable — some agents operate at
    the project level (e.g., Risk Prediction), others at the task level
    (e.g., Time Estimation), and some at neither (e.g., Reflection).
    execution_time: wall-clock seconds the agent took to complete.
    status: success | failed | partial | skipped
    """
    __tablename__ = "agent_logs"

    agent_name: Mapped[str] = mapped_column(String(60), nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    input_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    execution_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="success", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utc_now, nullable=False
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    project: Mapped["Project | None"] = relationship("Project", back_populates="agent_logs")
    task: Mapped["Task | None"] = relationship("Task", back_populates="agent_logs")

    # ── Indexes ───────────────────────────────────────────────────────────────
    __table_args__ = (
        Index("ix_agent_logs_agent_name_created_at", "agent_name", "created_at"),
        Index("ix_agent_logs_status", "status"),
        Index("ix_agent_logs_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return f"<AgentLog agent={self.agent_name} status={self.status} at={self.created_at}>"
