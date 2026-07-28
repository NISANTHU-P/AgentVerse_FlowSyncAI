from sqlalchemy import String, ForeignKey, UniqueConstraint, CheckConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, UUIDPrimaryKeyMixin
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.task import Task


class TaskDependency(Base, UUIDPrimaryKeyMixin):
    """
    Directed edge in the task dependency graph.
    Row meaning: task_id CANNOT start until depends_on_task_id is COMPLETED.

    The Dependency Agent reads this table to detect:
      - Blocked tasks
      - Critical path
      - Circular dependency risks

    Self-referencing FK constraint prevents a task from depending on itself.
    UniqueConstraint prevents duplicate edges.
    """
    __tablename__ = "task_dependencies"

    task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    depends_on_task_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Relationships ─────────────────────────────────────────────────────────
    task: Mapped["Task"] = relationship(
        "Task", foreign_keys=[task_id], back_populates="dependencies"
    )
    depends_on_task: Mapped["Task"] = relationship(
        "Task", foreign_keys=[depends_on_task_id], back_populates="dependents"
    )

    # ── Constraints ───────────────────────────────────────────────────────────
    __table_args__ = (
        UniqueConstraint("task_id", "depends_on_task_id", name="uq_task_dependency_pair"),
        CheckConstraint("task_id != depends_on_task_id", name="ck_no_self_dependency"),
        Index("ix_task_dependencies_depends_on", "depends_on_task_id"),
    )

    def __repr__(self) -> str:
        return f"<TaskDependency task={self.task_id} depends_on={self.depends_on_task_id}>"
