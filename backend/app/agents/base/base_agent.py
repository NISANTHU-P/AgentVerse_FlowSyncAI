"""
base_agent.py

Abstract BaseAgent — the foundation every FlowSync AI agent inherits from.

Lifecycle (called in order by run()):
  1. initialize()    — One-time setup: load config, warm up LLM client
  2. validate()      — Verify context has required fields for this agent
  3. execute()       — Core agent logic (MUST be overridden)
  4. post_process()  — Enrich, format, or persist the result
  5. cleanup()       — Release resources, close connections

Automatic behaviors provided by BaseAgent (agents get these for free):
  - Execution time measurement (perf_counter)
  - Structured logging at every lifecycle stage
  - AgentLog persistence to PostgreSQL
  - Exception → AgentResult conversion (no agent crashes the pipeline)
  - Timeout enforcement via asyncio.wait_for
  - Warning accumulation

Agents only need to implement:
  - agent_type  (class attribute)
  - execute()   (async method)
  - validate()  (optional override — default passes)
"""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType, AgentStatus
from app.agents.base.agent_memory import BaseAgentMemory
from app.agents.base.exceptions import (
    AgentException,
    AgentExecutionException,
    AgentTimeoutException,
    AgentValidationException,
)
from app.core.logging import get_logger


class BaseAgent(ABC):
    """
    Abstract base class for all 20 FlowSync AI agents.

    Class attributes (set on each subclass):
      agent_type     — AgentType enum value identifying this agent
      timeout        — Max seconds allowed for execute() (default: 60)
      description    — Human-readable description of what this agent does

    Instance attributes (injected via constructor):
      db             — AsyncSession for database reads/writes
      memory         — Optional memory backend (injected when available)
    """

    # ── Subclasses MUST set these ─────────────────────────────────────────────
    agent_type: ClassVar[AgentType]
    description: ClassVar[str] = "A FlowSync AI agent."
    timeout: ClassVar[float] = 60.0  # seconds

    def __init__(
        self,
        db: AsyncSession | None = None,
        memory: BaseAgentMemory | None = None,
    ) -> None:
        if not hasattr(self.__class__, "agent_type"):
            raise TypeError(
                f"{self.__class__.__name__} must define 'agent_type' as a class attribute."
            )
        self.db = db
        self.memory = memory
        self._logger = get_logger(f"agent.{self.agent_type.value}")
        self._warnings: list[str] = []
        self._initialized: bool = False

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def name(self) -> str:
        return self.agent_type.value

    # ── Lifecycle Hooks ───────────────────────────────────────────────────────

    async def initialize(self) -> None:
        """
        One-time setup called before validate().
        Override to warm up LLM clients, load config, or pre-fetch data.
        Default implementation is a no-op.
        """
        pass

    async def validate(self, context: AgentContext) -> None:
        """
        Verify the context contains everything this agent needs.
        Raise AgentValidationException with a clear message if not.

        Default implementation passes — override in agents that require
        specific fields (e.g., task_id, project_id).

        Example override:
            async def validate(self, context: AgentContext) -> None:
                if not context.project_id:
                    raise AgentValidationException(
                        self.agent_type, "project_id is required."
                    )
        """
        pass

    @abstractmethod
    async def execute(self, context: AgentContext) -> AgentResult:
        """
        Core agent logic. MUST be overridden by every agent subclass.

        Agents should:
          - Use self.db for database access
          - Use self.memory for semantic memory
          - Call self._warn(msg) for non-fatal issues
          - Return AgentResult.success_result(...) on success
          - Raise AgentExecutionException on unrecoverable failure
          - Never catch AgentException — BaseAgent.run() handles it
        """
        ...

    async def post_process(
        self,
        context: AgentContext,
        result: AgentResult,
    ) -> AgentResult:
        """
        Enrich or persist the result after execute() completes.
        Override to write to the database, push notifications, etc.
        Default implementation returns the result unchanged.
        """
        return result

    async def cleanup(self) -> None:
        """
        Release resources after the full lifecycle completes.
        Called even when execute() raises an exception.
        Default implementation is a no-op.
        """
        pass

    # ── Public Entry Point ────────────────────────────────────────────────────

    async def run(self, context: AgentContext) -> AgentResult:
        """
        Execute the full agent lifecycle and return a guaranteed AgentResult.

        This method NEVER raises — all exceptions are caught and converted
        to failure AgentResults so the Orchestrator pipeline never crashes.

        Execution order:
          initialize → validate → execute (with timeout) → post_process → cleanup
          (cleanup always runs, even on failure)
        """
        start = time.perf_counter()
        self._warnings = []

        self._logger.info(
            "Starting | request_id=%s | user=%s | project=%s",
            context.request_id,
            context.user_id,
            context.project_id,
        )

        result: AgentResult | None = None

        try:
            # ── Phase 1: Initialize ───────────────────────────────────────────
            if not self._initialized:
                await self.initialize()
                self._initialized = True

            # ── Phase 2: Validate ─────────────────────────────────────────────
            await self.validate(context)

            # ── Phase 3: Execute (with timeout) ───────────────────────────────
            try:
                result = await asyncio.wait_for(
                    self.execute(context),
                    timeout=self.timeout,
                )
            except asyncio.TimeoutError:
                elapsed = time.perf_counter() - start
                self._logger.error(
                    "Timeout after %.2fs | request_id=%s",
                    elapsed,
                    context.request_id,
                )
                raise AgentTimeoutException(self.agent_type, self.timeout)

            # ── Phase 4: Post-process ─────────────────────────────────────────
            result = await self.post_process(context, result)

            # Merge any warnings accumulated via self._warn()
            for warning in self._warnings:
                result.add_warning(warning)

            elapsed = time.perf_counter() - start
            result.execution_time = elapsed

            self._logger.info(
                "Completed | status=%s | time=%.3fs | request_id=%s",
                result.status,
                elapsed,
                context.request_id,
            )

        except AgentValidationException as exc:
            elapsed = time.perf_counter() - start
            self._logger.warning(
                "Validation failed | %s | request_id=%s",
                exc.message,
                context.request_id,
            )
            result = AgentResult.failure_result(
                self.agent_type,
                exc.message,
                errors=[exc.message],
                execution_time=elapsed,
            )
            result.status = AgentStatus.FAILED

        except AgentTimeoutException as exc:
            elapsed = time.perf_counter() - start
            result = AgentResult.timeout_result(
                self.agent_type,
                exc.timeout_seconds,
                execution_time=elapsed,
            )

        except AgentException as exc:
            elapsed = time.perf_counter() - start
            self._logger.error(
                "Agent error | %s | request_id=%s",
                exc.message,
                context.request_id,
                exc_info=True,
            )
            result = AgentResult.failure_result(
                self.agent_type,
                exc.message,
                errors=[exc.message],
                execution_time=elapsed,
            )

        except Exception as exc:
            elapsed = time.perf_counter() - start
            self._logger.error(
                "Unexpected error | %s | request_id=%s",
                str(exc),
                context.request_id,
                exc_info=True,
            )
            result = AgentResult.failure_result(
                self.agent_type,
                f"Unexpected error: {exc}",
                errors=[str(exc)],
                execution_time=elapsed,
            )

        finally:
            # ── Phase 5: Cleanup (always runs) ────────────────────────────────
            try:
                await self.cleanup()
            except Exception as cleanup_exc:
                self._logger.warning(
                    "Cleanup error (non-fatal): %s", cleanup_exc
                )

            # ── Persist to AgentLog ───────────────────────────────────────────
            if result is not None and self.db is not None:
                await self._persist_log(context, result)

        return result  # type: ignore[return-value]

    # ── Protected Helpers (available to all subclasses) ───────────────────────

    def _warn(self, message: str) -> None:
        """
        Accumulate a non-fatal warning during execute().
        Warnings are merged into the AgentResult by run() automatically.
        """
        self._warnings.append(message)
        self._logger.warning("Warning: %s", message)

    def _require_db(self) -> AsyncSession:
        """
        Return the database session or raise AgentExecutionException.
        Use in execute() when DB access is mandatory.
        """
        if self.db is None:
            raise AgentExecutionException(
                self.agent_type,
                "Database session is required but was not injected.",
            )
        return self.db

    def _require_memory(self) -> BaseAgentMemory:
        """
        Return the memory backend or raise AgentExecutionException.
        Use in execute() when memory access is mandatory.
        """
        if self.memory is None:
            raise AgentExecutionException(
                self.agent_type,
                "Memory backend is required but was not injected.",
            )
        return self.memory

    # ── Private Helpers ───────────────────────────────────────────────────────

    async def _persist_log(
        self,
        context: AgentContext,
        result: AgentResult,
    ) -> None:
        """
        Write an AgentLog row to PostgreSQL.
        Failures here are logged but never re-raised — logging must not
        affect the agent result returned to the Orchestrator.
        """
        try:
            from app.models.agent_log import AgentLog

            log = AgentLog(
                agent_name=self.name,
                project_id=context.project_id,
                task_id=context.task_id,
                input_summary=f"user={context.user_id} request={context.request_id}",
                output_summary=result.to_log_summary(),
                execution_time=result.execution_time,
                status=result.status.value,
            )
            self.db.add(log)  # type: ignore[union-attr]
            await self.db.flush()  # type: ignore[union-attr]
        except Exception as exc:
            self._logger.error("Failed to persist AgentLog: %s", exc)

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} type={self.name!r}>"
