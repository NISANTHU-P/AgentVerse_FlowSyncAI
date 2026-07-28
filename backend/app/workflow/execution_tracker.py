"""
execution_tracker.py

Tracks every dimension of a workflow execution in real time.

The ExecutionTracker is created by the WorkflowEngine at the start of
each run and updated by the engine at every step boundary and event.
It is the single source of truth for:
  - Per-step timing
  - Per-agent LLM usage (tokens, cost, latency)
  - Tool call counts
  - Retry counts
  - Error accumulation

At the end of a run, to_summary() produces the data that is written
into WorkflowHistoryEntry and returned to the caller.

Design:
  - Stateful, per-execution object — never shared across runs.
  - All mutation methods are synchronous (no I/O).
  - Subscribes to WorkflowEvents via record_event() so the engine
    can drive it with a single call per event.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from app.workflow.workflow_events import (
    WorkflowEvent,
    WorkflowEventType,
    StepStartedEvent,
    StepCompletedEvent,
    StepFailedEvent,
    StepRetriedEvent,
)
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


# ── Per-Step Stats ────────────────────────────────────────────────────────────

@dataclass
class StepStats:
    """Accumulated statistics for a single workflow step."""
    step_name: str
    attempts: int = 0
    total_execution_time: float = 0.0
    llm_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    tool_calls: int = 0
    errors: list[str] = field(default_factory=list)
    last_error: str | None = None
    succeeded: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_name": self.step_name,
            "attempts": self.attempts,
            "execution_time_seconds": round(self.total_execution_time, 3),
            "llm_calls": self.llm_calls,
            "tokens": {
                "input": self.input_tokens,
                "output": self.output_tokens,
                "total": self.input_tokens + self.output_tokens,
            },
            "cost_usd": round(self.cost_usd, 6),
            "tool_calls": self.tool_calls,
            "succeeded": self.succeeded,
            "errors": self.errors,
        }


# ── Execution Tracker ─────────────────────────────────────────────────────────

class ExecutionTracker:
    """
    Real-time execution tracker for a single workflow run.

    Created by WorkflowEngine at run start.
    Updated via record_event() and the explicit record_* methods.
    """

    def __init__(self, workflow_id: str, workflow_name: str) -> None:
        self._workflow_id = workflow_id
        self._workflow_name = workflow_name
        self._started_at: datetime = _utc_now()
        self._finished_at: datetime | None = None
        self._wall_start: float = time.perf_counter()

        # Per-step stats keyed by step name
        self._steps: dict[str, StepStats] = {}

        # Workflow-level aggregates
        self._total_llm_calls: int = 0
        self._total_input_tokens: int = 0
        self._total_output_tokens: int = 0
        self._total_tool_calls: int = 0
        self._total_cost_usd: float = 0.0
        self._errors: list[str] = []
        self._warnings: list[str] = []

        logger.debug(
            "ExecutionTracker started | workflow=%s | id=%s",
            workflow_name, workflow_id,
        )

    # ── Event-Driven Updates ──────────────────────────────────────────────────

    def record_event(self, event: WorkflowEvent) -> None:
        """
        Update tracker state from a workflow event.
        The engine calls this after emitting every event.
        """
        t = event.event_type

        if t == WorkflowEventType.STEP_STARTED:
            assert isinstance(event, StepStartedEvent)
            self._get_or_create_step(event.step_name).attempts += 1

        elif t == WorkflowEventType.STEP_COMPLETED:
            assert isinstance(event, StepCompletedEvent)
            stats = self._get_or_create_step(event.step_name)
            stats.total_execution_time += event.execution_time_seconds
            stats.succeeded = True
            logger.debug(
                "Step completed | workflow=%s | step=%s | time=%.3fs",
                self._workflow_name, event.step_name, event.execution_time_seconds,
            )

        elif t == WorkflowEventType.STEP_FAILED:
            assert isinstance(event, StepFailedEvent)
            stats = self._get_or_create_step(event.step_name)
            stats.errors.append(event.error)
            stats.last_error = event.error
            self._errors.append(f"[{event.step_name}] {event.error}")

        elif t == WorkflowEventType.STEP_RETRIED:
            assert isinstance(event, StepRetriedEvent)
            self._get_or_create_step(event.step_name).attempts += 1
            logger.info(
                "Step retry | workflow=%s | step=%s | attempt=%d",
                self._workflow_name, event.step_name, event.attempt,
            )

    # ── Explicit Recording Methods ────────────────────────────────────────────

    def record_llm_call(
        self,
        step_name: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
    ) -> None:
        """Record a single LLM call made during a step."""
        stats = self._get_or_create_step(step_name)
        stats.llm_calls += 1
        stats.input_tokens += input_tokens
        stats.output_tokens += output_tokens
        stats.cost_usd += cost_usd

        self._total_llm_calls += 1
        self._total_input_tokens += input_tokens
        self._total_output_tokens += output_tokens
        self._total_cost_usd += cost_usd

    def record_tool_call(self, step_name: str) -> None:
        """Record a single tool call made during a step."""
        self._get_or_create_step(step_name).tool_calls += 1
        self._total_tool_calls += 1

    def add_warning(self, warning: str) -> None:
        self._warnings.append(warning)

    def finish(self) -> None:
        """Mark the tracker as finished. Called by the engine on workflow end."""
        self._finished_at = _utc_now()

    # ── Accessors ─────────────────────────────────────────────────────────────

    @property
    def elapsed_seconds(self) -> float:
        return time.perf_counter() - self._wall_start

    @property
    def started_at(self) -> datetime:
        return self._started_at

    @property
    def finished_at(self) -> datetime | None:
        return self._finished_at

    @property
    def total_llm_calls(self) -> int:
        return self._total_llm_calls

    @property
    def total_tokens(self) -> int:
        return self._total_input_tokens + self._total_output_tokens

    @property
    def total_cost_usd(self) -> float:
        return self._total_cost_usd

    @property
    def total_tool_calls(self) -> int:
        return self._total_tool_calls

    @property
    def errors(self) -> list[str]:
        return list(self._errors)

    @property
    def warnings(self) -> list[str]:
        return list(self._warnings)

    def get_step_stats(self, step_name: str) -> StepStats | None:
        return self._steps.get(step_name)

    # ── Summary ───────────────────────────────────────────────────────────────

    def to_summary(self) -> dict[str, Any]:
        """
        Return a complete execution summary.
        Used to populate WorkflowHistoryEntry and the API response.
        """
        return {
            "workflow_id": self._workflow_id,
            "workflow_name": self._workflow_name,
            "started_at": self._started_at.isoformat(),
            "finished_at": self._finished_at.isoformat() if self._finished_at else None,
            "execution_time_seconds": round(self.elapsed_seconds, 3),
            "totals": {
                "llm_calls": self._total_llm_calls,
                "input_tokens": self._total_input_tokens,
                "output_tokens": self._total_output_tokens,
                "total_tokens": self.total_tokens,
                "cost_usd": round(self._total_cost_usd, 6),
                "tool_calls": self._total_tool_calls,
            },
            "steps": {name: stats.to_dict() for name, stats in self._steps.items()},
            "errors": self._errors,
            "warnings": self._warnings,
        }

    # ── Private ───────────────────────────────────────────────────────────────

    def _get_or_create_step(self, step_name: str) -> StepStats:
        if step_name not in self._steps:
            self._steps[step_name] = StepStats(step_name=step_name)
        return self._steps[step_name]

    def __repr__(self) -> str:
        return (
            f"<ExecutionTracker workflow={self._workflow_name!r} "
            f"elapsed={self.elapsed_seconds:.1f}s "
            f"steps={len(self._steps)}>"
        )
