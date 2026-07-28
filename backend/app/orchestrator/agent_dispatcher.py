"""
agent_dispatcher.py

Discovers, instantiates, and executes agents from the AgentRegistry.

Responsibilities:
  - Resolve agent classes from the AgentRegistry.
  - Instantiate agents with injected dependencies (db, memory).
  - Execute agents asynchronously via BaseAgent.run().
  - Emit AgentStarted/AgentCompleted/AgentFailed events.
  - Support parallel dispatch of multiple agents in one step.
  - Never contain retry logic (that is RetryManager's job).
  - Never contain failure classification (that is FailureHandler's job).

Injection contract:
  Every agent receives:
    - db:     Request-scoped AsyncSession (for DB tools)
    - memory: BaseAgentMemory (optional, from MemoryManager)

  The AgentContext carries:
    - user_id, project_id, goal_id, task_id
    - workflow_id, orchestration_id (in metadata)
    - LLMService, ToolRegistry (via WorkflowContext, not AgentContext)
"""

from __future__ import annotations

import asyncio
import time
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType
from app.agents.base.agent_memory import BaseAgentMemory
from app.orchestrator.orchestrator_events import (
    AgentStartedEvent,
    AgentCompletedEvent,
    AgentFailedEvent,
    OrchestratorEvent,
)
from app.orchestrator.orchestrator_exceptions import AgentDispatchError
from app.core.logging import get_logger

logger = get_logger(__name__)

# Type alias for the event callback
EventCallback = Any  # Callable[[OrchestratorEvent], None]


class AgentDispatcher:
    """
    Discovers and executes agents from the AgentRegistry.

    One instance is shared across the Orchestrator.
    Each dispatch call is fully isolated — no shared mutable state.
    """

    def __init__(
        self,
        agent_registry: AgentRegistry,
        db: AsyncSession | None = None,
        memory: BaseAgentMemory | None = None,
    ) -> None:
        self._registry = agent_registry
        self._db = db
        self._memory = memory

    # ── Single Agent Dispatch ─────────────────────────────────────────────────

    async def dispatch(
        self,
        agent_type: AgentType,
        context: AgentContext,
        *,
        orchestration_id: str = "",
        attempt: int = 1,
        emit: EventCallback | None = None,
    ) -> AgentResult:
        """
        Instantiate and run a single agent.

        Args:
            agent_type:       The agent to dispatch.
            context:          AgentContext scoped to this agent invocation.
            orchestration_id: For event correlation and logging.
            attempt:          Current attempt number (1-based).
            emit:             Optional synchronous event callback.

        Returns:
            AgentResult — guaranteed non-raising (BaseAgent.run() never raises).

        Raises:
            AgentDispatchError: If the agent class cannot be resolved or instantiated.
        """
        agent_name = agent_type.value

        # ── Resolve agent class ───────────────────────────────────────────────
        agent_class = self._registry.get_or_none(agent_type)
        if agent_class is None:
            raise AgentDispatchError(
                agent_name=agent_name,
                message=f"Agent '{agent_name}' is not registered.",
                orchestration_id=orchestration_id,
            )

        # ── Instantiate agent ─────────────────────────────────────────────────
        try:
            agent = agent_class(db=self._db, memory=self._memory)
        except Exception as exc:
            raise AgentDispatchError(
                agent_name=agent_name,
                message=f"Failed to instantiate agent: {exc}",
                orchestration_id=orchestration_id,
            ) from exc

        # ── Emit started event ────────────────────────────────────────────────
        started_event = AgentStartedEvent(
            orchestration_id=orchestration_id,
            user_id=context.user_id,
            agent_name=agent_name,
            attempt=attempt,
        )
        if emit:
            emit(started_event)

        logger.info(
            "Dispatching agent | orchestration=%s | agent=%s | attempt=%d",
            orchestration_id, agent_name, attempt,
        )

        # ── Execute ───────────────────────────────────────────────────────────
        start = time.perf_counter()
        result = await agent.run(context)
        elapsed = time.perf_counter() - start

        # ── Emit completed/failed event ───────────────────────────────────────
        if result.success:
            completed_event = AgentCompletedEvent(
                orchestration_id=orchestration_id,
                user_id=context.user_id,
                agent_name=agent_name,
                execution_time_seconds=elapsed,
                success=True,
                attempt=attempt,
            )
            if emit:
                emit(completed_event)
            logger.info(
                "Agent completed | orchestration=%s | agent=%s | time=%.3fs",
                orchestration_id, agent_name, elapsed,
            )
        else:
            failed_event = AgentFailedEvent(
                orchestration_id=orchestration_id,
                user_id=context.user_id,
                agent_name=agent_name,
                error=result.errors[0] if result.errors else result.message,
                attempt=attempt,
            )
            if emit:
                emit(failed_event)
            logger.warning(
                "Agent failed | orchestration=%s | agent=%s | status=%s | error=%s",
                orchestration_id, agent_name, result.status.value,
                result.errors[0] if result.errors else result.message,
            )

        return result

    # ── Parallel Dispatch ─────────────────────────────────────────────────────

    async def dispatch_parallel(
        self,
        agent_types: list[AgentType],
        context: AgentContext,
        *,
        orchestration_id: str = "",
        attempt: int = 1,
        emit: EventCallback | None = None,
    ) -> dict[AgentType, AgentResult]:
        """
        Dispatch multiple agents concurrently using asyncio.gather.

        All agents receive the same AgentContext (same scope).
        Results are returned as a dict keyed by AgentType.

        Failures in individual agents do NOT cancel other parallel agents.
        """
        if not agent_types:
            return {}

        logger.info(
            "Parallel dispatch | orchestration=%s | agents=%s",
            orchestration_id, [a.value for a in agent_types],
        )

        tasks = [
            self.dispatch(
                agent_type=agent_type,
                context=context,
                orchestration_id=orchestration_id,
                attempt=attempt,
                emit=emit,
            )
            for agent_type in agent_types
        ]

        results_list: list[AgentResult] = await asyncio.gather(*tasks)
        return dict(zip(agent_types, results_list))

    # ── Dependency Injection ──────────────────────────────────────────────────

    def with_db(self, db: AsyncSession) -> AgentDispatcher:
        """Return a new dispatcher with the given DB session injected."""
        return AgentDispatcher(
            agent_registry=self._registry,
            db=db,
            memory=self._memory,
        )

    def with_memory(self, memory: BaseAgentMemory) -> AgentDispatcher:
        """Return a new dispatcher with the given memory backend injected."""
        return AgentDispatcher(
            agent_registry=self._registry,
            db=self._db,
            memory=memory,
        )
