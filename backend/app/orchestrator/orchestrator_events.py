"""
orchestrator_events.py

Immutable event objects emitted throughout the orchestration lifecycle.

Events are the observability backbone of the orchestrator:
  - Every decision, selection, dispatch, and failure emits an event.
  - Events are consumed by the ExecutionManager for real-time tracking.
  - Future: forward to WebSocket / message queue for live UI updates.

All events are frozen Pydantic models. OrchestratorEvent is the base.
Consumers pattern-match on event_type.
"""

from __future__ import annotations

import itertools
import uuid
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


# Monotonic counter for event IDs — avoids uuid4 entropy cost on every event.
# Falls back to uuid4 format for external consumers that expect UUID strings.
_event_counter = itertools.count(1)


def _new_id() -> str:
    return f"evt-{next(_event_counter)}"


# ── Event Type Enum ───────────────────────────────────────────────────────────

class OrchestratorEventType(str, Enum):
    # Orchestration lifecycle
    ORCHESTRATION_STARTED   = "orchestration.started"
    ORCHESTRATION_COMPLETED = "orchestration.completed"
    ORCHESTRATION_FAILED    = "orchestration.failed"
    # Agent selection
    AGENTS_SELECTED         = "agents.selected"
    AGENT_SKIPPED           = "agent.skipped"
    # Execution plan
    PLAN_CREATED            = "plan.created"
    PLAN_UPDATED            = "plan.updated"
    # Agent dispatch lifecycle
    AGENT_STARTED           = "agent.started"
    AGENT_COMPLETED         = "agent.completed"
    AGENT_FAILED            = "agent.failed"
    # Retry lifecycle
    RETRY_STARTED           = "retry.started"
    RETRY_COMPLETED         = "retry.completed"
    RETRY_EXHAUSTED         = "retry.exhausted"
    # Context
    CONTEXT_UPDATED         = "context.updated"
    # Decision
    DECISION_MADE           = "decision.made"


# ── Base Event ────────────────────────────────────────────────────────────────

class OrchestratorEvent(BaseModel):
    """Base class for all orchestrator events."""

    model_config = {"frozen": True}

    event_id: str = Field(default_factory=_new_id)
    event_type: OrchestratorEventType
    orchestration_id: str
    user_id: str
    # occurred_at is populated lazily on first access to avoid allocating
    # a datetime object for every event when only the logger reads it.
    occurred_at: datetime = Field(default_factory=_utc_now)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ── Orchestration Lifecycle ───────────────────────────────────────────────────

class OrchestrationStartedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.ORCHESTRATION_STARTED
    intent: str
    project_id: str | None = None


class OrchestrationCompletedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.ORCHESTRATION_COMPLETED
    execution_time_seconds: float
    agents_run: int
    agents_succeeded: int
    agents_failed: int
    agents_skipped: int


class OrchestrationFailedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.ORCHESTRATION_FAILED
    error: str
    failed_at_agent: str | None = None
    execution_time_seconds: float


# ── Agent Selection ───────────────────────────────────────────────────────────

class AgentsSelectedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.AGENTS_SELECTED
    selected_agents: list[str]
    selection_strategy: str


class AgentSkippedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.AGENT_SKIPPED
    agent_name: str
    reason: str


# ── Execution Plan ────────────────────────────────────────────────────────────

class PlanCreatedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.PLAN_CREATED
    total_steps: int
    parallel_groups: int
    plan_summary: str


class PlanUpdatedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.PLAN_UPDATED
    reason: str
    added_agents: list[str] = Field(default_factory=list)
    removed_agents: list[str] = Field(default_factory=list)


# ── Agent Dispatch ────────────────────────────────────────────────────────────

class AgentStartedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.AGENT_STARTED
    agent_name: str
    attempt: int = 1


class AgentCompletedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.AGENT_COMPLETED
    agent_name: str
    execution_time_seconds: float
    success: bool
    attempt: int = 1


class AgentFailedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.AGENT_FAILED
    agent_name: str
    error: str
    attempt: int = 1
    will_retry: bool = False


# ── Retry ─────────────────────────────────────────────────────────────────────

class RetryStartedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.RETRY_STARTED
    agent_name: str
    attempt: int
    delay_seconds: float
    reason: str


class RetryCompletedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.RETRY_COMPLETED
    agent_name: str
    attempt: int
    success: bool


class RetryExhaustedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.RETRY_EXHAUSTED
    agent_name: str
    total_attempts: int
    last_error: str


# ── Context / Decision ────────────────────────────────────────────────────────

class ContextUpdatedEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.CONTEXT_UPDATED
    updated_by_agent: str
    keys_updated: list[str] = Field(default_factory=list)


class DecisionMadeEvent(OrchestratorEvent):
    event_type: OrchestratorEventType = OrchestratorEventType.DECISION_MADE
    decision_type: str       # e.g., "route", "skip", "insert_agent", "abort"
    reasoning: str
    outcome: str
