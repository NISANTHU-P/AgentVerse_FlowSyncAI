"""
execution_manager.py

Tracks the real-time state of all agents within one orchestration run.

Responsibilities:
  - Record agent start, completion, failure, and skip events.
  - Track execution timing per agent.
  - Maintain counts of running, completed, failed, and skipped agents.
  - Provide a live snapshot of orchestration progress.
  - Produce a final execution summary for history and API responses.

Design:
  - One ExecutionManager instance per orchestration run.
  - All mutation methods are synchronous (no I/O).
  - Thread-safe for the asyncio event loop (single-threaded mutations).
  - Consumed by the Orchestrator to build OrchestrationResult.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class AgentExecutionStatus(str, Enum):
    PENDING   = "pending"
    RUNNING   = "running"
    COMPLETED = "completed"
    FAILED    = "failed"
    SKIPPED   = "skipped"
    RETRYING  = "retrying"


@dataclass
class AgentExecutionRecord:
    """Per-agent execution record within one orchestration run."""
    agent_name: str
    status: AgentExecutionStatus = AgentExecutionStatus.PENDING
    attempt: int = 0
    started_at: datetime | None = None
    finished_at: datetime | None = None
    execution_time_seconds: float = 0.0
    result: AgentResult | None = None
    errors: list[str] = field(default_factory=list)
    skip_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "status": self.status.value,
            "attempt": self.attempt,
            "execution_time_seconds": round(self.execution_time_seconds, 3),
            "errors": self.errors,
            "skip_reason": self.skip_reason,
        }


class ExecutionManager:
    """
    Real-time execution tracker for a single orchestration run.

    Created by the Orchestrator at run start.
    Updated by the Orchestrator at every agent lifecycle boundary.
    """

    def __init__(self, orchestration_id: str) -> None:
        self._orchestration_id = orchestration_id
        self._records: dict[str, AgentExecutionRecord] = {}
        self._wall_start = time.perf_counter()
        self._started_at = _utc_now()
        self._finished_at: datetime | None = None

        logger.debug(
            "ExecutionManager created | orchestration=%s", orchestration_id
        )

    # ── Agent Lifecycle ───────────────────────────────────────────────────────

    def record_start(self, agent_type: AgentType, attempt: int = 1) -> None:
        """Mark an agent as started."""
        record = self._get_or_create(agent_type)
        record.status = AgentExecutionStatus.RUNNING
        record.attempt = attempt
        record.started_at = _utc_now()
        logger.debug(
            "Agent started | orchestration=%s | agent=%s | attempt=%d",
            self._orchestration_id, agent_type.value, attempt,
        )

    def record_completion(
        self,
        agent_type: AgentType,
        result: AgentResult,
    ) -> None:
        """Mark an agent as completed (success or partial)."""
        record = self._get_or_create(agent_type)
        record.status = AgentExecutionStatus.COMPLETED
        record.finished_at = _utc_now()
        record.result = result
        if record.started_at:
            delta = (record.finished_at - record.started_at).total_seconds()
            record.execution_time_seconds = delta

    def record_failure(
        self,
        agent_type: AgentType,
        result: AgentResult,
        *,
        will_retry: bool = False,
    ) -> None:
        """Mark an agent as failed."""
        record = self._get_or_create(agent_type)
        record.status = (
            AgentExecutionStatus.RETRYING if will_retry
            else AgentExecutionStatus.FAILED
        )
        record.finished_at = _utc_now()
        record.result = result
        record.errors.extend(result.errors)
        if record.started_at:
            delta = (record.finished_at - record.started_at).total_seconds()
            record.execution_time_seconds = delta

    def record_skip(self, agent_type: AgentType, reason: str) -> None:
        """Mark an agent as skipped."""
        record = self._get_or_create(agent_type)
        record.status = AgentExecutionStatus.SKIPPED
        record.skip_reason = reason
        record.finished_at = _utc_now()
        logger.debug(
            "Agent skipped | orchestration=%s | agent=%s | reason=%s",
            self._orchestration_id, agent_type.value, reason,
        )

    def finish(self) -> None:
        """Mark the orchestration run as finished."""
        self._finished_at = _utc_now()

    # ── Counts ────────────────────────────────────────────────────────────────

    @property
    def total_agents(self) -> int:
        return len(self._records)

    @property
    def running_count(self) -> int:
        return self._count_by_status(AgentExecutionStatus.RUNNING)

    @property
    def completed_count(self) -> int:
        return self._count_by_status(AgentExecutionStatus.COMPLETED)

    @property
    def failed_count(self) -> int:
        return self._count_by_status(AgentExecutionStatus.FAILED)

    @property
    def skipped_count(self) -> int:
        return self._count_by_status(AgentExecutionStatus.SKIPPED)

    @property
    def elapsed_seconds(self) -> float:
        return time.perf_counter() - self._wall_start

    # ── Accessors ─────────────────────────────────────────────────────────────

    def get_record(self, agent_type: AgentType) -> AgentExecutionRecord | None:
        return self._records.get(agent_type.value)

    def get_result(self, agent_type: AgentType) -> AgentResult | None:
        record = self._records.get(agent_type.value)
        return record.result if record else None

    def all_records(self) -> list[AgentExecutionRecord]:
        return list(self._records.values())

    def failed_agents(self) -> list[str]:
        return [
            name for name, r in self._records.items()
            if r.status == AgentExecutionStatus.FAILED
        ]

    def completed_agents(self) -> list[str]:
        return [
            name for name, r in self._records.items()
            if r.status == AgentExecutionStatus.COMPLETED
        ]

    # ── Summary ───────────────────────────────────────────────────────────────

    def to_summary(self) -> dict[str, Any]:
        """Return a complete execution summary for history and API responses."""
        # Single pass over records instead of 4 separate _count_by_status calls
        completed = failed = skipped = running = 0
        for r in self._records.values():
            s = r.status
            if s == AgentExecutionStatus.COMPLETED:
                completed += 1
            elif s == AgentExecutionStatus.FAILED:
                failed += 1
            elif s == AgentExecutionStatus.SKIPPED:
                skipped += 1
            elif s == AgentExecutionStatus.RUNNING:
                running += 1
        return {
            "orchestration_id": self._orchestration_id,
            "started_at": self._started_at.isoformat(),
            "finished_at": self._finished_at.isoformat() if self._finished_at else None,
            "elapsed_seconds": round(self.elapsed_seconds, 3),
            "counts": {
                "total": len(self._records),
                "completed": completed,
                "failed": failed,
                "skipped": skipped,
                "running": running,
            },
            "agents": {
                name: record.to_dict()
                for name, record in self._records.items()
            },
        }

    # ── Private ───────────────────────────────────────────────────────────────

    def _get_or_create(self, agent_type: AgentType) -> AgentExecutionRecord:
        name = agent_type.value
        if name not in self._records:
            self._records[name] = AgentExecutionRecord(agent_name=name)
        return self._records[name]

    def _count_by_status(self, status: AgentExecutionStatus) -> int:
        return sum(1 for r in self._records.values() if r.status == status)

    def __repr__(self) -> str:
        return (
            f"<ExecutionManager orchestration={self._orchestration_id!r} "
            f"total={self.total_agents} "
            f"completed={self.completed_count} "
            f"failed={self.failed_count}>"
        )
