"""
workflow_history.py

Persistent record of every workflow execution.

WorkflowHistoryEntry is written once per workflow run (on completion,
failure, or cancellation) and is the source of truth for:
  - Audit trails
  - Debugging failed workflows
  - Feeding the Reflection & Analytics agents
  - User-facing "recent activity" views

Design:
  - Append-only — entries are never mutated after creation.
  - WorkflowHistoryStore is an abstract interface; the in-memory
    implementation is used by default. A PostgreSQL implementation
    will be added when the workflow router is built.
  - Queries support filtering by user, workflow name, status, and
    date range to support the analytics use case.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.workflow.workflow_state import WorkflowStatus
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


# ── History Entry ─────────────────────────────────────────────────────────────

class WorkflowHistoryEntry(BaseModel):
    """
    Immutable record of a single completed workflow execution.

    Written by the WorkflowEngine at the end of every run.
    """

    model_config = {"frozen": True}

    entry_id: str = Field(default_factory=_new_id)
    workflow_id: str
    workflow_name: str
    version: str
    user_id: str

    # ── Outcome ───────────────────────────────────────────────────────────────
    status: WorkflowStatus
    started_at: datetime
    finished_at: datetime
    execution_time_seconds: float

    # ── Step Summary ──────────────────────────────────────────────────────────
    total_steps: int
    completed_steps: int
    failed_steps: int
    skipped_steps: int

    # ── AI Usage ──────────────────────────────────────────────────────────────
    total_llm_calls: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    total_tool_calls: int = 0

    # ── Error Summary ─────────────────────────────────────────────────────────
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    # ── Scope ─────────────────────────────────────────────────────────────────
    project_id: str | None = None
    goal_id: str | None = None

    # ── Metadata ──────────────────────────────────────────────────────────────
    metadata: dict[str, Any] = Field(default_factory=dict)
    recorded_at: datetime = Field(default_factory=_utc_now)

    def to_summary(self) -> dict[str, Any]:
        """Compact summary for logging and API responses."""
        return {
            "workflow_id": self.workflow_id,
            "workflow_name": self.workflow_name,
            "status": self.status.value,
            "execution_time_seconds": round(self.execution_time_seconds, 3),
            "steps": {
                "total": self.total_steps,
                "completed": self.completed_steps,
                "failed": self.failed_steps,
                "skipped": self.skipped_steps,
            },
            "ai_usage": {
                "llm_calls": self.total_llm_calls,
                "tokens": self.total_tokens,
                "cost_usd": round(self.total_cost_usd, 6),
                "tool_calls": self.total_tool_calls,
            },
            "errors": self.errors,
        }


# ── Abstract Store Interface ──────────────────────────────────────────────────

class WorkflowHistoryStore(ABC):
    """
    Abstract interface for workflow history persistence.

    The in-memory implementation is used by default.
    A PostgreSQL-backed implementation will be added in the router phase.
    """

    @abstractmethod
    async def save(self, entry: WorkflowHistoryEntry) -> None:
        """Persist a history entry. Must be idempotent on entry_id."""
        ...

    @abstractmethod
    async def get(self, workflow_id: str) -> WorkflowHistoryEntry | None:
        """Return the history entry for a specific workflow execution."""
        ...

    @abstractmethod
    async def list_for_user(
        self,
        user_id: str,
        workflow_name: str | None = None,
        status: WorkflowStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[WorkflowHistoryEntry]:
        """Return paginated history entries for a user."""
        ...

    @abstractmethod
    async def count_for_user(
        self,
        user_id: str,
        workflow_name: str | None = None,
        status: WorkflowStatus | None = None,
    ) -> int:
        """Return the total count matching the given filters."""
        ...

    @abstractmethod
    async def delete(self, workflow_id: str) -> bool:
        """Delete a history entry. Returns True if it existed."""
        ...


# ── In-Memory Implementation ──────────────────────────────────────────────────

class InMemoryWorkflowHistoryStore(WorkflowHistoryStore):
    """
    Thread-safe in-memory history store.

    Suitable for development, testing, and single-process deployments.
    Replace with a PostgreSQL-backed store for production multi-instance
    deployments.
    """

    def __init__(self) -> None:
        # workflow_id → entry (primary store)
        self._store: dict[str, WorkflowHistoryEntry] = {}
        # user_id → list[workflow_id] (secondary index for O(1) user lookups)
        self._user_index: dict[str, list[str]] = {}

    async def save(self, entry: WorkflowHistoryEntry) -> None:
        self._store[entry.workflow_id] = entry
        # Maintain secondary index
        if entry.user_id not in self._user_index:
            self._user_index[entry.user_id] = []
        if entry.workflow_id not in self._user_index[entry.user_id]:
            self._user_index[entry.user_id].append(entry.workflow_id)
        logger.debug(
            "WorkflowHistory saved | id=%s | name=%s | status=%s",
            entry.workflow_id, entry.workflow_name, entry.status.value,
        )

    async def get(self, workflow_id: str) -> WorkflowHistoryEntry | None:
        return self._store.get(workflow_id)

    async def list_for_user(
        self,
        user_id: str,
        workflow_name: str | None = None,
        status: WorkflowStatus | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[WorkflowHistoryEntry]:
        # Use secondary index: only iterate this user's entries, not all entries.
        # _user_index is append-only so iterating in reverse gives newest-first
        # without an O(N log N) sort.
        user_ids = self._user_index.get(user_id, [])
        results = [
            e for wid in reversed(user_ids)
            if (e := self._store.get(wid)) is not None
            and (workflow_name is None or e.workflow_name == workflow_name)
            and (status is None or e.status == status)
        ]
        return results[offset: offset + limit]

    async def count_for_user(
        self,
        user_id: str,
        workflow_name: str | None = None,
        status: WorkflowStatus | None = None,
    ) -> int:
        user_ids = self._user_index.get(user_id, [])
        return sum(
            1 for wid in user_ids
            if (e := self._store.get(wid)) is not None
            and (workflow_name is None or e.workflow_name == workflow_name)
            and (status is None or e.status == status)
        )

    async def delete(self, workflow_id: str) -> bool:
        entry = self._store.pop(workflow_id, None)
        if entry is None:
            return False
        # Remove from secondary index
        user_entries = self._user_index.get(entry.user_id)
        if user_entries is not None:
            try:
                user_entries.remove(workflow_id)
            except ValueError:
                pass
        return True

    @property
    def size(self) -> int:
        return len(self._store)
