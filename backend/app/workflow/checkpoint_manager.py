"""
checkpoint_manager.py

Saves and restores workflow execution state at step boundaries.

Checkpointing enables:
  - Recovery from transient failures (LLM timeout, DB blip) without
    re-running already-completed steps.
  - Pause/resume: a workflow can be paused mid-execution and resumed
    later from the exact step where it stopped.
  - Debugging: inspect the full state at any step boundary.

Design:
  - CheckpointManager is an abstract interface; the in-memory
    implementation is used by default.
  - A checkpoint stores both WorkflowState (execution progress) and
    WorkflowContext (domain data snapshot, excluding AI references).
  - Checkpoints are keyed by (workflow_id, step_name) so the engine
    can restore to any completed step, not just the last one.
  - The engine calls save_checkpoint() after every successful step
    and restore_checkpoint() on recovery.
"""

from __future__ import annotations

import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field

from app.workflow.workflow_state import WorkflowState
from app.workflow.workflow_context import WorkflowContext
from app.workflow.workflow_exceptions import WorkflowCheckpointError
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _new_id() -> str:
    return str(uuid.uuid4())


# ── Checkpoint Model ──────────────────────────────────────────────────────────

class Checkpoint(BaseModel):
    """
    A point-in-time snapshot of workflow execution state.

    Stores both the WorkflowState (progress tracking) and the
    WorkflowContext domain data snapshot (serialized, no AI refs).
    """

    model_config = {"frozen": True}

    checkpoint_id: str = Field(default_factory=_new_id)
    workflow_id: str
    workflow_name: str
    step_name: str                        # Step that was just completed
    created_at: datetime = Field(default_factory=_utc_now)

    # Serialized snapshots — stored as plain dicts for JSON portability
    state_snapshot: dict[str, Any]        # WorkflowState.to_snapshot()
    context_snapshot: dict[str, Any]      # WorkflowContext.to_snapshot()

    def to_log_line(self) -> str:
        return (
            f"checkpoint_id={self.checkpoint_id} "
            f"workflow={self.workflow_name} "
            f"step={self.step_name} "
            f"at={self.created_at.isoformat()}"
        )


# ── Abstract Interface ────────────────────────────────────────────────────────

class CheckpointManager(ABC):
    """
    Abstract interface for checkpoint persistence.

    The engine depends on this interface — never on a concrete backend.
    Swap implementations without touching the engine.
    """

    @abstractmethod
    async def save(
        self,
        state: WorkflowState,
        context: WorkflowContext,
    ) -> Checkpoint:
        """
        Persist a checkpoint for the current step.

        Args:
            state:   Current WorkflowState (mutable runtime progress).
            context: Current WorkflowContext (domain data snapshot).

        Returns:
            The persisted Checkpoint with its generated checkpoint_id.

        Raises:
            WorkflowCheckpointError on persistence failure.
        """
        ...

    @abstractmethod
    async def restore(
        self,
        workflow_id: str,
        step_name: str | None = None,
    ) -> Checkpoint | None:
        """
        Restore the most recent checkpoint for a workflow.

        Args:
            workflow_id: The workflow execution to restore.
            step_name:   If provided, restore the checkpoint for that
                         specific step. If None, restore the latest.

        Returns:
            The Checkpoint if found, None otherwise.
        """
        ...

    @abstractmethod
    async def list_checkpoints(self, workflow_id: str) -> list[Checkpoint]:
        """Return all checkpoints for a workflow, ordered by creation time."""
        ...

    @abstractmethod
    async def delete_all(self, workflow_id: str) -> int:
        """
        Delete all checkpoints for a workflow.
        Called after successful completion to free storage.
        Returns the number of checkpoints deleted.
        """
        ...

    # ── Convenience Helpers ───────────────────────────────────────────────────

    async def restore_state(self, workflow_id: str) -> WorkflowState | None:
        """Restore and deserialize the WorkflowState from the latest checkpoint."""
        checkpoint = await self.restore(workflow_id)
        if checkpoint is None:
            return None
        return WorkflowState.from_snapshot(checkpoint.state_snapshot)

    async def restore_context_snapshot(
        self, workflow_id: str
    ) -> dict[str, Any] | None:
        """Return the raw context snapshot dict from the latest checkpoint."""
        checkpoint = await self.restore(workflow_id)
        if checkpoint is None:
            return None
        return checkpoint.context_snapshot


# ── In-Memory Implementation ──────────────────────────────────────────────────

class InMemoryCheckpointManager(CheckpointManager):
    """
    In-memory checkpoint manager.

    Suitable for development, testing, and single-process deployments.
    Checkpoints are lost on process restart — use a persistent backend
    (Redis, PostgreSQL) for production recovery scenarios.

    Storage layout:
      _store[workflow_id] = list[Checkpoint]  (ordered by creation time)
    """

    def __init__(self) -> None:
        # workflow_id → ordered list of checkpoints
        self._store: dict[str, list[Checkpoint]] = {}

    async def save(
        self,
        state: WorkflowState,
        context: WorkflowContext,
    ) -> Checkpoint:
        try:
            checkpoint = Checkpoint(
                workflow_id=state.workflow_id,
                workflow_name=state.workflow_name,
                step_name=state.current_step or "__init__",
                state_snapshot=state.to_snapshot(),
                context_snapshot=context.to_snapshot(),
            )
            if state.workflow_id not in self._store:
                self._store[state.workflow_id] = []
            self._store[state.workflow_id].append(checkpoint)

            logger.info("Checkpoint saved | %s", checkpoint.to_log_line())
            return checkpoint

        except Exception as exc:
            raise WorkflowCheckpointError(
                message=f"Failed to save checkpoint: {exc}",
                workflow_id=state.workflow_id,
            ) from exc

    async def restore(
        self,
        workflow_id: str,
        step_name: str | None = None,
    ) -> Checkpoint | None:
        checkpoints = self._store.get(workflow_id, [])
        if not checkpoints:
            return None

        if step_name is None:
            checkpoint = checkpoints[-1]
        else:
            checkpoint = next(
                (c for c in reversed(checkpoints) if c.step_name == step_name),
                None,
            )

        if checkpoint:
            logger.info("Checkpoint restored | %s", checkpoint.to_log_line())
        return checkpoint

    async def list_checkpoints(self, workflow_id: str) -> list[Checkpoint]:
        return list(self._store.get(workflow_id, []))

    async def delete_all(self, workflow_id: str) -> int:
        checkpoints = self._store.pop(workflow_id, [])
        count = len(checkpoints)
        if count:
            logger.debug(
                "Checkpoints deleted | workflow_id=%s | count=%d",
                workflow_id, count,
            )
        return count

    @property
    def total_checkpoints(self) -> int:
        return sum(len(v) for v in self._store.values())
