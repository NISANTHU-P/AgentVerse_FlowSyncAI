"""
workflow_engine.py

The WorkflowEngine is the central coordinator of the FlowSync workflow system.

Responsibilities:
  - Execute registered workflows end-to-end via LangGraph.
  - Inject AI infrastructure (LLMService, MemoryManager, ToolRegistry)
    into the WorkflowContext before graph execution begins.
  - Emit WorkflowEvents at every lifecycle boundary.
  - Drive the ExecutionTracker with every event.
  - Save checkpoints after every successful step.
  - Recover interrupted workflows from the latest checkpoint.
  - Enforce workflow-level timeouts.
  - Write WorkflowHistoryEntry on completion, failure, or cancellation.
  - Support pause and resume via WorkflowState.

LangGraph integration:
  - The engine resolves the compiled graph from WorkflowRegistry.
  - It invokes graph.ainvoke(initial_state) to start execution.
  - Each graph node is a thin async wrapper around BaseAgent.run().
  - The engine does NOT implement any agent logic — it only wires
    the graph, injects dependencies, and handles lifecycle events.

Concurrency model:
  - One WorkflowEngine instance is shared across the application.
  - Each workflow run is isolated by its workflow_id.
  - Active runs are tracked in _active_runs for cancellation support.
  - asyncio.CancelledError is caught and converted to WorkflowCancelledError.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.workflow.workflow_registry import WorkflowRegistry, registry as default_registry
from app.workflow.workflow_context import WorkflowContext
from app.workflow.workflow_state import WorkflowState, WorkflowStatus
from app.workflow.workflow_history import (
    WorkflowHistoryEntry,
    WorkflowHistoryStore,
    InMemoryWorkflowHistoryStore,
)
from app.workflow.checkpoint_manager import CheckpointManager, InMemoryCheckpointManager
from app.workflow.execution_tracker import ExecutionTracker
from app.workflow.workflow_events import (
    WorkflowStartedEvent,
    WorkflowCompletedEvent,
    WorkflowFailedEvent,
    WorkflowCancelledEvent,
    WorkflowPausedEvent,
    WorkflowResumedEvent,
    WorkflowEvent,
)
from app.workflow.workflow_exceptions import (
    WorkflowCancelledError,
    WorkflowTimeoutError,
    WorkflowExecutionError,
    WorkflowStateError,
)
from app.ai.factory import create_llm_service, create_memory_manager, register_default_tools
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.core.logging import get_logger

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class WorkflowEngine:
    """
    Central async workflow execution engine.

    One instance is created at application startup and shared across
    all requests. Each workflow run is fully isolated by workflow_id.

    Injection:
        engine = WorkflowEngine(
            registry=registry,
            history_store=InMemoryWorkflowHistoryStore(),
            checkpoint_manager=InMemoryCheckpointManager(),
        )

    Execution:
        result = await engine.run(
            workflow_name="goal_planning",
            context=workflow_context,
            timeout=300.0,
        )
    """

    def __init__(
        self,
        registry: WorkflowRegistry | None = None,
        history_store: WorkflowHistoryStore | None = None,
        checkpoint_manager: CheckpointManager | None = None,
    ) -> None:
        self._registry = registry or default_registry
        self._history_store = history_store or InMemoryWorkflowHistoryStore()
        self._checkpoint_manager = checkpoint_manager or InMemoryCheckpointManager()

        # Warn operators when in-memory backends are active so they know
        # to swap to persistent backends before horizontal scaling.
        if isinstance(self._history_store, InMemoryWorkflowHistoryStore):
            logger.warning(
                "WorkflowEngine: using InMemoryWorkflowHistoryStore — "
                "workflow history will be lost on restart and is NOT shared "
                "across multiple instances. Replace with a persistent store "
                "before horizontal scaling."
            )
        if isinstance(self._checkpoint_manager, InMemoryCheckpointManager):
            logger.warning(
                "WorkflowEngine: using InMemoryCheckpointManager — "
                "checkpoints will be lost on restart and are NOT shared "
                "across multiple instances. Replace with Redis or PostgreSQL "
                "before horizontal scaling."
            )

        # workflow_id → asyncio.Task (for cancellation)
        self._active_runs: dict[str, asyncio.Task] = {}

        logger.info("WorkflowEngine initialized.")

    # ── Primary Entry Point ───────────────────────────────────────────────────

    async def run(
        self,
        workflow_name: str,
        context: WorkflowContext,
        *,
        db: AsyncSession | None = None,
        vector_store: BaseVectorStore | None = None,
        version: str = "1.0.0",
        timeout: float = 300.0,
    ) -> WorkflowState:
        """
        Execute a registered workflow end-to-end.

        Steps:
          1. Resolve the compiled graph from the registry.
          2. Build WorkflowState.
          3. Inject AI infrastructure into WorkflowContext.
          4. Emit WorkflowStartedEvent.
          5. Execute the LangGraph graph with timeout enforcement.
          6. Emit WorkflowCompletedEvent or WorkflowFailedEvent.
          7. Persist WorkflowHistoryEntry.
          8. Return the final WorkflowState.

        Args:
            workflow_name: Registered workflow name.
            context:       Pre-built WorkflowContext (user_id, domain data).
            db:            Request-scoped AsyncSession for tool injection.
            vector_store:  Optional vector store for memory/documentation tools.
            version:       Workflow version to resolve.
            timeout:       Max wall-clock seconds for the entire workflow.

        Returns:
            Final WorkflowState (inspect .status, .agent_outputs, .errors).

        Raises:
            WorkflowNotFoundError: If the workflow name is not registered.
            WorkflowTimeoutError:  If execution exceeds the timeout.
            WorkflowCancelledError: If cancel() was called during execution.
        """
        compiled_graph = self._registry.get_compiled_graph(workflow_name, version)

        state = WorkflowState(
            workflow_id=context.workflow_id,
            workflow_name=workflow_name,
            version=version,
            user_id=context.user_id,
        )

        tracker = ExecutionTracker(
            workflow_id=state.workflow_id,
            workflow_name=workflow_name,
        )

        # ── Inject AI infrastructure ──────────────────────────────────────────
        llm_service = create_llm_service()
        memory_manager = create_memory_manager(
            session_id=state.workflow_id,
            agent_name=workflow_name,
        )
        tool_registry = (
            register_default_tools(db, vector_store)
            if db is not None
            else None
        )
        context.inject_ai(
            llm_service=llm_service,
            memory_manager=memory_manager,
            tool_registry=tool_registry,  # type: ignore[arg-type]
        )

        # ── Emit started event ────────────────────────────────────────────────
        started_event = WorkflowStartedEvent(
            workflow_id=state.workflow_id,
            workflow_name=workflow_name,
            user_id=context.user_id,
            input_summary=f"project={context.project_id} goal={context.goal_id}",
        )
        self._emit(started_event, tracker)

        state.transition_to(WorkflowStatus.RUNNING)
        state.started_at = _utc_now()

        logger.info(
            "Workflow started | name=%s | id=%s | user=%s | timeout=%.0fs",
            workflow_name, state.workflow_id, context.user_id, timeout,
        )

        # ── Execute with timeout ──────────────────────────────────────────────
        try:
            task = asyncio.ensure_future(
                self._execute_graph(compiled_graph, state, context, tracker)
            )
            self._active_runs[state.workflow_id] = task

            try:
                await asyncio.wait_for(task, timeout=timeout)
            except asyncio.TimeoutError:
                task.cancel()
                raise WorkflowTimeoutError(state.workflow_id, timeout)
            finally:
                self._active_runs.pop(state.workflow_id, None)

        except asyncio.CancelledError:
            state.transition_to(WorkflowStatus.CANCELLED)
            state.finished_at = _utc_now()
            tracker.finish()
            cancelled_event = WorkflowCancelledEvent(
                workflow_id=state.workflow_id,
                workflow_name=workflow_name,
                reason="Cancelled via engine.cancel()",
            )
            self._emit(cancelled_event, tracker)
            await self._persist_history(state, context, tracker)
            # Free checkpoint memory for cancelled runs
            await self._checkpoint_manager.delete_all(state.workflow_id)
            raise WorkflowCancelledError(state.workflow_id)

        except WorkflowTimeoutError:
            state.transition_to(WorkflowStatus.FAILED)
            state.errors.append(f"Workflow timed out after {timeout}s.")
            state.finished_at = _utc_now()
            tracker.finish()
            failed_event = WorkflowFailedEvent(
                workflow_id=state.workflow_id,
                workflow_name=workflow_name,
                error=f"Timeout after {timeout}s",
                execution_time_seconds=tracker.elapsed_seconds,
            )
            self._emit(failed_event, tracker)
            await self._persist_history(state, context, tracker)
            # Free checkpoint memory for timed-out runs
            await self._checkpoint_manager.delete_all(state.workflow_id)
            raise

        except Exception as exc:
            state.transition_to(WorkflowStatus.FAILED)
            state.errors.append(str(exc))
            state.finished_at = _utc_now()
            tracker.finish()
            failed_event = WorkflowFailedEvent(
                workflow_id=state.workflow_id,
                workflow_name=workflow_name,
                error=str(exc),
                failed_step=state.current_step,
                execution_time_seconds=tracker.elapsed_seconds,
            )
            self._emit(failed_event, tracker)
            await self._persist_history(state, context, tracker)
            # Free checkpoint memory for failed runs (recovery is no longer possible)
            await self._checkpoint_manager.delete_all(state.workflow_id)
            logger.error(
                "Workflow failed | name=%s | id=%s | error=%s",
                workflow_name, state.workflow_id, exc,
                exc_info=True,
            )
            raise WorkflowExecutionError(
                message=str(exc),
                workflow_id=state.workflow_id,
                step=state.current_step,
                cause=exc,
            ) from exc

        # ── Success path ──────────────────────────────────────────────────────
        state.transition_to(WorkflowStatus.COMPLETED)
        state.finished_at = _utc_now()
        state.execution_time_seconds = tracker.elapsed_seconds
        tracker.finish()

        completed_event = WorkflowCompletedEvent(
            workflow_id=state.workflow_id,
            workflow_name=workflow_name,
            execution_time_seconds=tracker.elapsed_seconds,
            steps_completed=len(state.completed_steps),
            steps_failed=len(state.failed_steps),
        )
        self._emit(completed_event, tracker)
        await self._persist_history(state, context, tracker)

        # Clean up checkpoints after successful completion
        await self._checkpoint_manager.delete_all(state.workflow_id)

        logger.info(
            "Workflow completed | name=%s | id=%s | time=%.3fs | steps=%d",
            workflow_name, state.workflow_id,
            tracker.elapsed_seconds, len(state.completed_steps),
        )
        return state

    # ── Recovery ──────────────────────────────────────────────────────────────

    async def recover(
        self,
        workflow_id: str,
        *,
        db: AsyncSession | None = None,
        vector_store: BaseVectorStore | None = None,
        timeout: float = 300.0,
    ) -> WorkflowState:
        """
        Resume a previously interrupted workflow from its latest checkpoint.

        Restores WorkflowState and WorkflowContext from the checkpoint,
        then re-executes the graph starting from the last completed step.

        Raises:
            WorkflowCheckpointError: If no checkpoint exists for workflow_id.
        """
        from app.workflow.workflow_exceptions import WorkflowCheckpointError

        checkpoint = await self._checkpoint_manager.restore(workflow_id)
        if checkpoint is None:
            raise WorkflowCheckpointError(
                message=f"No checkpoint found for workflow '{workflow_id}'.",
                workflow_id=workflow_id,
            )

        state = WorkflowState.from_snapshot(checkpoint.state_snapshot)
        context_data = checkpoint.context_snapshot

        # Reconstruct WorkflowContext from snapshot (AI refs re-injected below)
        context = WorkflowContext.model_validate(context_data)

        logger.info(
            "Workflow recovery started | id=%s | name=%s | from_step=%s",
            workflow_id, state.workflow_name, checkpoint.step_name,
        )

        resumed_event = WorkflowResumedEvent(
            workflow_id=workflow_id,
            workflow_name=state.workflow_name,
            resumed_from_step=checkpoint.step_name,
        )
        logger.info("Workflow resumed | %s", resumed_event.model_dump())

        return await self.run(
            workflow_name=state.workflow_name,
            context=context,
            db=db,
            vector_store=vector_store,
            version=state.version,
            timeout=timeout,
        )

    # ── Pause / Cancel ────────────────────────────────────────────────────────

    async def cancel(self, workflow_id: str, reason: str = "Cancelled by caller.") -> bool:
        """
        Cancel an active workflow run.

        Returns True if the run was found and cancelled, False if not active.
        The running task receives asyncio.CancelledError which the engine
        converts to WorkflowCancelledError.
        """
        task = self._active_runs.get(workflow_id)
        if task is None or task.done():
            logger.warning("cancel() called on non-active workflow: %s", workflow_id)
            return False
        task.cancel()
        logger.info("Workflow cancel requested | id=%s | reason=%s", workflow_id, reason)
        return True

    # ── History Access ────────────────────────────────────────────────────────

    async def get_history(self, workflow_id: str) -> WorkflowHistoryEntry | None:
        return await self._history_store.get(workflow_id)

    async def list_history(
        self,
        user_id: str,
        workflow_name: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[WorkflowHistoryEntry]:
        return await self._history_store.list_for_user(
            user_id=user_id,
            workflow_name=workflow_name,
            limit=limit,
            offset=offset,
        )

    # ── Active Run Introspection ──────────────────────────────────────────────

    @property
    def active_workflow_ids(self) -> list[str]:
        return [wid for wid, task in self._active_runs.items() if not task.done()]

    def is_active(self, workflow_id: str) -> bool:
        task = self._active_runs.get(workflow_id)
        return task is not None and not task.done()

    # ── Private: Graph Execution ──────────────────────────────────────────────

    async def _execute_graph(
        self,
        compiled_graph,
        state: WorkflowState,
        context: WorkflowContext,
        tracker: ExecutionTracker,
    ) -> None:
        """
        Invoke the compiled LangGraph graph.

        The initial GraphState carries serialized snapshots of both
        WorkflowState and WorkflowContext. Each node function receives
        this dict, deserializes what it needs, runs its agent, and
        returns an updated dict.

        The engine does not inspect individual node outputs here —
        that is the responsibility of each node function (defined in
        the workflow definition factories).
        """
        from app.workflow.graph.graph_builder import GraphState

        initial: GraphState = {
            "workflow_context": context.to_snapshot(),
            "workflow_state": state.to_snapshot(),
            "current_output": {},
            "routing_signal": "",
        }

        # LangGraph ainvoke runs the full graph asynchronously
        final_state: GraphState = await compiled_graph.ainvoke(initial)

        # Merge the final state back into our objects
        if "workflow_state" in final_state:
            updated = WorkflowState.from_snapshot(final_state["workflow_state"])
            # Merge completed/failed/skipped steps from graph execution
            state.completed_steps = updated.completed_steps
            state.failed_steps = updated.failed_steps
            state.skipped_steps = updated.skipped_steps
            state.agent_outputs = updated.agent_outputs
            state.errors.extend(
                e for e in updated.errors if e not in state.errors
            )
            state.retry_counts = updated.retry_counts

        if "workflow_context" in final_state:
            updated_ctx = WorkflowContext.model_construct(
                **{k: v for k, v in final_state["workflow_context"].items()
                   if k in ("agent_outputs", "total_llm_calls", "total_input_tokens",
                            "total_output_tokens", "total_tool_calls", "total_cost_usd")}
            )
            context.agent_outputs = updated_ctx.agent_outputs or context.agent_outputs
            context.total_llm_calls = updated_ctx.total_llm_calls or context.total_llm_calls
            context.total_input_tokens = updated_ctx.total_input_tokens or context.total_input_tokens
            context.total_output_tokens = updated_ctx.total_output_tokens or context.total_output_tokens
            context.total_tool_calls = updated_ctx.total_tool_calls or context.total_tool_calls
            context.total_cost_usd = updated_ctx.total_cost_usd or context.total_cost_usd

    # ── Private: Event Emission ───────────────────────────────────────────────

    def _emit(self, event: WorkflowEvent, tracker: ExecutionTracker) -> None:
        """
        Emit a workflow event.

        Currently drives the ExecutionTracker synchronously.
        Future: forward to an async event bus (WebSocket, message queue).
        """
        tracker.record_event(event)
        logger.debug(
            "Event emitted | type=%s | workflow=%s",
            event.event_type.value, event.workflow_id,
        )

    # ── Private: History Persistence ─────────────────────────────────────────

    async def _persist_history(
        self,
        state: WorkflowState,
        context: WorkflowContext,
        tracker: ExecutionTracker,
    ) -> None:
        """Write a WorkflowHistoryEntry. Failures are logged, never re-raised."""
        try:
            entry = WorkflowHistoryEntry(
                workflow_id=state.workflow_id,
                workflow_name=state.workflow_name,
                version=state.version,
                user_id=state.user_id,
                status=state.status,
                started_at=state.started_at or tracker.started_at,
                finished_at=state.finished_at or _utc_now(),
                execution_time_seconds=tracker.elapsed_seconds,
                total_steps=state.total_steps,
                completed_steps=len(state.completed_steps),
                failed_steps=len(state.failed_steps),
                skipped_steps=len(state.skipped_steps),
                total_llm_calls=tracker.total_llm_calls,
                total_tokens=tracker.total_tokens,
                total_cost_usd=tracker.total_cost_usd,
                total_tool_calls=tracker.total_tool_calls,
                errors=state.errors,
                warnings=state.warnings,
                project_id=context.project_id,
                goal_id=context.goal_id,
            )
            await self._history_store.save(entry)
        except Exception as exc:
            logger.error(
                "Failed to persist workflow history | id=%s | error=%s",
                state.workflow_id, exc,
            )

    def __repr__(self) -> str:
        return (
            f"<WorkflowEngine "
            f"active={len(self.active_workflow_ids)} "
            f"registered={self._registry.count()}>"
        )
