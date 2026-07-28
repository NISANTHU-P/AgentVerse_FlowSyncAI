"""
workflow_events.py

Immutable event objects emitted throughout the workflow lifecycle.

Events are the observability backbone of the engine:
  - Every state transition emits an event.
  - The ExecutionTracker subscribes to events to build its statistics.
  - Events can be forwarded to external systems (WebSockets, message queues)
    without coupling the engine to any specific transport.

Design:
  - All events are frozen Pydantic models — immutable after creation.
  - WorkflowEvent is the discriminated union base; consumers pattern-match
    on event_type to handle specific events.
  - Timestamps are always UTC.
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


# ── Event Type Enum ───────────────────────────────────────────────────────────

class WorkflowEventType(str, Enum):
    # Workflow lifecycle
    WORKFLOW_STARTED    = "workflow.started"
    WORKFLOW_COMPLETED  = "workflow.completed"
    WORKFLOW_FAILED     = "workflow.failed"
    WORKFLOW_CANCELLED  = "workflow.cancelled"
    WORKFLOW_PAUSED     = "workflow.paused"
    WORKFLOW_RESUMED    = "workflow.resumed"
    # Step / agent lifecycle
    STEP_STARTED        = "step.started"
    STEP_COMPLETED      = "step.completed"
    STEP_FAILED         = "step.failed"
    STEP_SKIPPED        = "step.skipped"
    STEP_RETRIED        = "step.retried"
    # Checkpoint lifecycle
    CHECKPOINT_SAVED    = "checkpoint.saved"
    CHECKPOINT_RESTORED = "checkpoint.restored"
    CHECKPOINT_FAILED   = "checkpoint.failed"


# ── Base Event ────────────────────────────────────────────────────────────────

class WorkflowEvent(BaseModel):
    """
    Base class for all workflow events.

    Every event carries:
      event_id     — globally unique identifier for deduplication
      event_type   — discriminator for pattern matching
      workflow_id  — which workflow execution emitted this event
      workflow_name — human-readable workflow name
      occurred_at  — UTC timestamp of emission
      metadata     — arbitrary extra data for specific event types
    """

    model_config = {"frozen": True}

    event_id: str = Field(default_factory=_new_id)
    event_type: WorkflowEventType
    workflow_id: str
    workflow_name: str
    occurred_at: datetime = Field(default_factory=_utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Workflow Lifecycle Events ─────────────────────────────────────────────────

class WorkflowStartedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_STARTED
    user_id: str
    input_summary: str = ""


class WorkflowCompletedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_COMPLETED
    execution_time_seconds: float
    steps_completed: int
    steps_failed: int


class WorkflowFailedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_FAILED
    error: str
    failed_step: str | None = None
    execution_time_seconds: float


class WorkflowCancelledEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_CANCELLED
    reason: str


class WorkflowPausedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_PAUSED
    paused_at_step: str


class WorkflowResumedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.WORKFLOW_RESUMED
    resumed_from_step: str


# ── Step / Agent Lifecycle Events ─────────────────────────────────────────────

class StepStartedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.STEP_STARTED
    step_name: str
    attempt: int = 1


class StepCompletedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.STEP_COMPLETED
    step_name: str
    execution_time_seconds: float
    attempt: int = 1


class StepFailedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.STEP_FAILED
    step_name: str
    error: str
    attempt: int = 1
    will_retry: bool = False


class StepSkippedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.STEP_SKIPPED
    step_name: str
    reason: str


class StepRetriedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.STEP_RETRIED
    step_name: str
    attempt: int
    delay_seconds: float


# ── Checkpoint Events ─────────────────────────────────────────────────────────

class CheckpointSavedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.CHECKPOINT_SAVED
    checkpoint_id: str
    step_name: str


class CheckpointRestoredEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.CHECKPOINT_RESTORED
    checkpoint_id: str
    restored_to_step: str


class CheckpointFailedEvent(WorkflowEvent):
    event_type: WorkflowEventType = WorkflowEventType.CHECKPOINT_FAILED
    error: str
    operation: str  # "save" or "restore"
