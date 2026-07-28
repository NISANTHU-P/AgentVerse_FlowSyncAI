"""
context_manager.py

Manages the shared WorkflowContext throughout an orchestration run.

Responsibilities:
  - Build the initial WorkflowContext from an OrchestrationRequest.
  - Merge agent outputs back into the shared context after each step.
  - Maintain intermediate variables and execution metadata.
  - Provide scoped context snapshots for individual agent invocations.
  - Track all context mutations for observability.

Design:
  - One OrchestratorContextManager instance per orchestration run.
  - Wraps the WorkflowContext — never replaces it.
  - All mutations are logged at DEBUG level.
  - to_agent_context() derives a narrowed AgentContext for each agent.
"""

from __future__ import annotations

import time
from typing import Any

from app.workflow.workflow_context import WorkflowContext
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType
from app.core.logging import get_logger

logger = get_logger(__name__)


class OrchestratorContextManager:
    """
    Per-run context manager for the Orchestrator.

    Wraps a WorkflowContext and provides:
      - Scoped AgentContext derivation per agent invocation.
      - Agent output merging after each step.
      - Intermediate variable storage (scratch space for the orchestrator).
      - Mutation history for debugging.
    """

    def __init__(
        self,
        context: WorkflowContext,
        orchestration_id: str,
    ) -> None:
        self._context = context
        self._orchestration_id = orchestration_id
        self._scratch: dict[str, Any] = {}
        # Bounded mutation log — keeps only the last 200 entries
        self._mutation_log: list[tuple[str, str, str]] = []
        self._MUTATION_LOG_LIMIT = 200

        logger.debug(
            "OrchestratorContextManager created | orchestration=%s | workflow=%s",
            orchestration_id, context.workflow_name,
        )

    # ── Context Access ────────────────────────────────────────────────────────

    @property
    def workflow_context(self) -> WorkflowContext:
        return self._context

    # ── AgentContext Derivation ───────────────────────────────────────────────

    def build_agent_context(
        self,
        agent_type: AgentType,
        *,
        project_id: str | None = None,
        goal_id: str | None = None,
        task_id: str | None = None,
    ) -> AgentContext:
        """
        Derive a narrowed AgentContext for a specific agent invocation.

        Merges orchestration metadata into the context so agents can
        correlate their execution back to the orchestration run.
        """
        ctx = self._context.to_agent_context(
            project_id=project_id,
            goal_id=goal_id,
            task_id=task_id,
            extra_metadata={
                "orchestration_id": self._orchestration_id,
                "agent_type": agent_type.value,
            },
        )
        logger.debug(
            "AgentContext built | orchestration=%s | agent=%s | project=%s",
            self._orchestration_id, agent_type.value, ctx.project_id,
        )
        return ctx

    # ── Agent Output Merging ──────────────────────────────────────────────────

    def merge_agent_result(self, agent_type: AgentType, result: AgentResult) -> None:
        """
        Merge a completed agent's output into the shared WorkflowContext.

        Stores the full result.data dict under the agent's name key.
        Also accumulates LLM usage statistics if present in result.metadata.
        """
        step_name = agent_type.value
        self._context.store_agent_output(step_name, result.data)

        # Accumulate LLM usage if the agent reported it
        usage = result.metadata.get("token_usage", {})
        if usage:
            self._context.record_llm_usage(
                input_tokens=usage.get("input_tokens", 0),
                output_tokens=usage.get("output_tokens", 0),
                cost_usd=usage.get("cost_usd", 0.0),
            )

        self._log_mutation(
            key=f"agent_output.{step_name}",
            description=f"merged result | status={result.status.value} | keys={list(result.data.keys())}",
        )
        logger.debug(
            "Context updated | orchestration=%s | agent=%s | output_keys=%s",
            self._orchestration_id, step_name, list(result.data.keys()),
        )

    # ── Scratch Space ─────────────────────────────────────────────────────────

    def set_scratch(self, key: str, value: Any) -> None:
        """Store an orchestrator-level intermediate value."""
        self._scratch[key] = value
        self._log_mutation(key=f"scratch.{key}", description="set")

    def get_scratch(self, key: str, default: Any = None) -> Any:
        return self._scratch.get(key, default)

    def has_scratch(self, key: str) -> bool:
        return key in self._scratch

    def scratch_snapshot(self) -> dict[str, Any]:
        return dict(self._scratch)

    # ── Domain Data Enrichment ────────────────────────────────────────────────

    def set_projects(self, projects: list[dict[str, Any]]) -> None:
        self._context.projects = projects
        self._log_mutation("projects", f"loaded {len(projects)} projects")

    def set_goals(self, goals: list[dict[str, Any]]) -> None:
        self._context.goals = goals
        self._log_mutation("goals", f"loaded {len(goals)} goals")

    def set_tasks(self, tasks: list[dict[str, Any]]) -> None:
        self._context.tasks = tasks
        self._log_mutation("tasks", f"loaded {len(tasks)} tasks")

    def set_schedules(self, schedules: list[dict[str, Any]]) -> None:
        self._context.schedules = schedules
        self._log_mutation("schedules", f"loaded {len(schedules)} schedules")

    def set_calendar_events(self, events: list[dict[str, Any]]) -> None:
        self._context.calendar_events = events
        self._log_mutation("calendar_events", f"loaded {len(events)} events")

    def set_notifications(self, notifications: list[dict[str, Any]]) -> None:
        self._context.notifications = notifications
        self._log_mutation("notifications", f"loaded {len(notifications)} notifications")

    # ── Agent Output Accessors ────────────────────────────────────────────────

    def get_agent_output(self, agent_type: AgentType) -> dict[str, Any] | None:
        return self._context.get_agent_output(agent_type.value)

    def has_agent_output(self, agent_type: AgentType) -> bool:
        return self._context.get_agent_output(agent_type.value) is not None

    def all_agent_outputs(self) -> dict[str, dict[str, Any]]:
        return dict(self._context.agent_outputs)

    # ── Execution Statistics ──────────────────────────────────────────────────

    def execution_stats(self) -> dict[str, Any]:
        return self._context.execution_stats()

    # ── Mutation History ──────────────────────────────────────────────────────

    def mutation_log(self) -> list[dict[str, str]]:
        return [
            {"timestamp": ts, "key": key, "description": desc}
            for ts, key, desc in self._mutation_log
        ]

    # ── Private ───────────────────────────────────────────────────────────────

    def _log_mutation(self, key: str, description: str) -> None:
        if len(self._mutation_log) >= self._MUTATION_LOG_LIMIT:
            # Drop the oldest entry to keep the list bounded
            self._mutation_log.pop(0)
        self._mutation_log.append((str(time.time()), key, description))

    def __repr__(self) -> str:
        return (
            f"<OrchestratorContextManager "
            f"orchestration={self._orchestration_id!r} "
            f"mutations={len(self._mutation_log)}>"
        )
