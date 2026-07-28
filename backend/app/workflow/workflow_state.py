"""
workflow_state.py

WorkflowState is the mutable runtime state of a single workflow execution.

Design principles:
  - One WorkflowState instance per workflow run — created by the engine,
    threaded through every LangGraph node via the graph state dict.
  - Tracks the full execution lifecycle: status, steps, errors, timing.
  - agent_outputs stores the AgentResult from every completed step so
    downstream steps can read upstream results from shared state.
  - Serializable to dict for checkpoint persistence and history storage.
  - WorkflowStatus is the single source of truth for valid transitions.

Valid status transitions:
  PENDING → RUNNING → COMPLETED
                    → FAILED
                    → CANCELLED
  RUNNING → PAUSED  → RUNNING (resume)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


class WorkflowStatus(str, Enum):
    """All valid lifecycle states for a workflow execution."""
    PENDING   = "pending"
    RUNNING   = "running"
    PAUSED    = "paused"
    COMPLETED = "completed"
    FAILED    = "failed"
    CANCELLED = "cancelled"


# Allowed transitions: current_status → set of valid next statuses
_VALID_TRANSITIONS: dict[WorkflowStatus, set[WorkflowStatus]] = {
    WorkflowStatus.PENDING:   {WorkflowStatus.RUNNING, WorkflowStatus.CANCELLED},
    WorkflowStatus.RUNNING:   {WorkflowStatus.PAUSED, WorkflowStatus.COMPLETED,
                               WorkflowStatus.FAILED, WorkflowStatus.CANCELLED},
    WorkflowStatus.PAUSED:    {WorkflowStatus.RUNNING, WorkflowStatus.CANCELLED},
    WorkflowStatus.COMPLETED: set(),
    WorkflowStatus.FAILED:    set(),
    WorkflowStatus.CANCELLED: set(),
}


class StepRecord(BaseModel):
    """Immutable record of a single step execution attempt."""
    step_name: str
    status: str                          # "completed" | "failed" | "skipped"
    attempt: int = 1
    started_at: datetime = Field(default_factory=_utc_now)
    finished_at: datetime | None = None
    execution_time_seconds: float = 0.0
    error: str | None = None

    model_config = {"frozen": False}


class WorkflowState(BaseModel):
    """
    Mutable runtime state for a single workflow execution.

    Threaded through every LangGraph node as part of the graph state.
    The engine reads and writes this object — agents never touch it directly.
    """

    # ── Identity ──────────────────────────────────────────────────────────────
    workflow_id: str = Field(default_factory=_new_id)
    workflow_name: str
    version: str = "1.0.0"

    # ── Ownership ─────────────────────────────────────────────────────────────
    user_id: str

    # ── Lifecycle ─────────────────────────────────────────────────────────────
    status: WorkflowStatus = WorkflowStatus.PENDING
    current_step: str | None = None
    completed_steps: list[str] = Field(default_factory=list)
    failed_steps: list[str] = Field(default_factory=list)
    skipped_steps: list[str] = Field(default_factory=list)
    step_records: list[StepRecord] = Field(default_factory=list)

    # ── Timing ────────────────────────────────────────────────────────────────
    started_at: datetime | None = None
    finished_at: datetime | None = None
    execution_time_seconds: float = 0.0

    # ── Outputs ───────────────────────────────────────────────────────────────
    # Keyed by step name — stores the serialized AgentResult.data from each step
    agent_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)

    # ── Errors ────────────────────────────────────────────────────────────────
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    # ── Retry tracking ────────────────────────────────────────────────────────
    retry_counts: dict[str, int] = Field(default_factory=dict)

    # ── Checkpoint ────────────────────────────────────────────────────────────
    last_checkpoint_id: str | None = None
    last_checkpoint_at: datetime | None = None

    model_config = {"frozen": False}

    # ── State Transition ──────────────────────────────────────────────────────

    def transition_to(self, new_status: WorkflowStatus) -> None:
        """
        Apply a status transition, enforcing the allowed transition table.
        Raises WorkflowStateError on illegal transitions.
        """
        from app.workflow.workflow_exceptions import WorkflowStateError

        allowed = _VALID_TRANSITIONS.get(self.status, set())
        if new_status not in allowed:
            raise WorkflowStateError(
                workflow_id=self.workflow_id,
                current=self.status.value,
                attempted=new_status.value,
            )
        self.status = new_status

    # ── Step Lifecycle ────────────────────────────────────────────────────────

    def begin_step(self, step_name: str, attempt: int = 1) -> StepRecord:
        """Mark a step as started and set it as the current step."""
        self.current_step = step_name
        record = StepRecord(step_name=step_name, status="running", attempt=attempt)
        self.step_records.append(record)
        self.retry_counts[step_name] = attempt
        return record

    def complete_step(
        self,
        step_name: str,
        output: dict[str, Any] | None = None,
        execution_time: float = 0.0,
    ) -> None:
        """Mark the current step as completed and store its output."""
        if step_name not in self.completed_steps:
            self.completed_steps.append(step_name)
        if output is not None:
            self.agent_outputs[step_name] = output
        self._finish_step_record(step_name, "completed", execution_time)

    def fail_step(self, step_name: str, error: str, execution_time: float = 0.0) -> None:
        """Mark the current step as failed and record the error."""
        if step_name not in self.failed_steps:
            self.failed_steps.append(step_name)
        self.errors.append(f"[{step_name}] {error}")
        self._finish_step_record(step_name, "failed", execution_time, error)

    def skip_step(self, step_name: str, reason: str) -> None:
        """Mark a step as skipped (Orchestrator decided not to run it)."""
        if step_name not in self.skipped_steps:
            self.skipped_steps.append(step_name)
        record = StepRecord(
            step_name=step_name,
            status="skipped",
            finished_at=_utc_now(),
        )
        self.step_records.append(record)

    # ── Convenience Accessors ─────────────────────────────────────────────────

    @property
    def is_terminal(self) -> bool:
        """True when the workflow has reached a final state."""
        return self.status in {
            WorkflowStatus.COMPLETED,
            WorkflowStatus.FAILED,
            WorkflowStatus.CANCELLED,
        }

    @property
    def total_steps(self) -> int:
        return (
            len(self.completed_steps)
            + len(self.failed_steps)
            + len(self.skipped_steps)
        )

    def get_step_output(self, step_name: str) -> dict[str, Any] | None:
        """Return the output dict stored for a completed step, or None."""
        return self.agent_outputs.get(step_name)

    def get_retry_count(self, step_name: str) -> int:
        return self.retry_counts.get(step_name, 0)

    # ── Serialization ─────────────────────────────────────────────────────────

    def to_snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot for checkpoint persistence."""
        return self.model_dump(mode="json")

    @classmethod
    def from_snapshot(cls, data: dict[str, Any]) -> WorkflowState:
        """Reconstruct a WorkflowState from a persisted snapshot."""
        return cls.model_validate(data)

    # ── Private ───────────────────────────────────────────────────────────────

    def _finish_step_record(
        self,
        step_name: str,
        status: str,
        execution_time: float,
        error: str | None = None,
    ) -> None:
        now = _utc_now()
        for record in reversed(self.step_records):
            if record.step_name == step_name and record.status == "running":
                record.status = status
                record.finished_at = now
                record.execution_time_seconds = execution_time
                record.error = error
                break

    def __repr__(self) -> str:
        return (
            f"<WorkflowState id={self.workflow_id!r} "
            f"name={self.workflow_name!r} "
            f"status={self.status.value} "
            f"step={self.current_step!r}>"
        )
