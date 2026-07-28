"""
workflow_context.py

WorkflowContext is the shared, request-scoped data envelope threaded
through every node in a LangGraph workflow graph.

Design principles:
  - Carries all domain data agents need without requiring DB calls
    inside the graph nodes themselves (data is pre-loaded by the engine).
  - Holds references to AI infrastructure (LLMService, MemoryManager,
    ToolRegistry) so agents receive them via context, not global state.
  - NOT frozen — the engine enriches it as the workflow progresses
    (e.g., appending loaded tasks, calendar events, agent outputs).
  - Separates identity/scope (user_id, project_id) from loaded data
    (projects list, tasks list) so agents always know what scope they
    are operating in even before data is loaded.

Relationship to AgentContext:
  WorkflowContext is the workflow-level envelope.
  AgentContext is derived from it per-agent invocation by the engine.
  The engine calls context.to_agent_context(task_id=...) to narrow scope.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, Field

if TYPE_CHECKING:
    from app.ai.llm.llm_service import LLMService
    from app.ai.memory.memory_manager import MemoryManager
    from app.ai.tools.tool_registry import ToolRegistry


def _new_id() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class WorkflowContext(BaseModel):
    """
    Shared context envelope for a single workflow execution.

    Injected into every graph node by the WorkflowEngine.
    Agents read from it; the engine writes to it between steps.

    Domain data fields (projects, goals, tasks, etc.) start as empty
    lists and are populated by the engine's data-loading phase before
    the first agent node runs.
    """

    model_config = {"arbitrary_types_allowed": True, "frozen": False}

    # ── Identity & Scope ──────────────────────────────────────────────────────
    workflow_id: str = Field(default_factory=_new_id)
    request_id: str = Field(default_factory=_new_id)
    conversation_id: str = Field(default_factory=_new_id)
    user_id: str
    project_id: str | None = None
    goal_id: str | None = None
    task_id: str | None = None

    # ── Workflow Metadata ─────────────────────────────────────────────────────
    workflow_name: str
    workflow_version: str = "1.0.0"
    created_at: datetime = Field(default_factory=_utc_now)

    # ── Domain Data (pre-loaded by engine before graph execution) ─────────────
    # Raw dicts — serialized from Pydantic schema models for JSON safety
    projects: list[dict[str, Any]] = Field(default_factory=list)
    goals: list[dict[str, Any]] = Field(default_factory=list)
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    schedules: list[dict[str, Any]] = Field(default_factory=list)
    calendar_events: list[dict[str, Any]] = Field(default_factory=list)
    notifications: list[dict[str, Any]] = Field(default_factory=list)

    # ── AI Infrastructure (injected by engine, excluded from serialization) ───
    llm_service: Any | None = Field(default=None, exclude=True)
    memory_manager: Any | None = Field(default=None, exclude=True)
    tool_registry: Any | None = Field(default=None, exclude=True)

    # ── Agent Outputs (accumulated as workflow progresses) ────────────────────
    # Keyed by agent/step name — stores each agent's result data dict
    agent_outputs: dict[str, dict[str, Any]] = Field(default_factory=dict)

    # ── Execution Statistics ──────────────────────────────────────────────────
    total_llm_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tool_calls: int = 0
    total_cost_usd: float = 0.0

    # ── Arbitrary Extra Data ──────────────────────────────────────────────────
    metadata: dict[str, Any] = Field(default_factory=dict)

    # ── AI Infrastructure Accessors ───────────────────────────────────────────

    def require_llm(self) -> "LLMService":
        """Return the LLMService or raise if not injected."""
        if self.llm_service is None:
            raise RuntimeError(
                "LLMService is not injected into WorkflowContext. "
                "Ensure the WorkflowEngine calls context.inject_ai() before execution."
            )
        return self.llm_service  # type: ignore[return-value]

    def require_memory(self) -> "MemoryManager":
        """Return the MemoryManager or raise if not injected."""
        if self.memory_manager is None:
            raise RuntimeError(
                "MemoryManager is not injected into WorkflowContext."
            )
        return self.memory_manager  # type: ignore[return-value]

    def require_tools(self) -> "ToolRegistry":
        """Return the ToolRegistry or raise if not injected."""
        if self.tool_registry is None:
            raise RuntimeError(
                "ToolRegistry is not injected into WorkflowContext."
            )
        return self.tool_registry  # type: ignore[return-value]

    def inject_ai(
        self,
        llm_service: "LLMService",
        memory_manager: "MemoryManager",
        tool_registry: "ToolRegistry",
    ) -> None:
        """Inject AI infrastructure references. Called once by the engine."""
        self.llm_service = llm_service
        self.memory_manager = memory_manager
        self.tool_registry = tool_registry

    # ── Agent Output Management ───────────────────────────────────────────────

    def store_agent_output(self, step_name: str, output: dict[str, Any]) -> None:
        """Store a completed agent's output so downstream steps can read it."""
        self.agent_outputs[step_name] = output

    def get_agent_output(self, step_name: str) -> dict[str, Any] | None:
        """Return a previous step's output, or None if not yet completed."""
        return self.agent_outputs.get(step_name)

    # ── Token / Cost Accumulation ─────────────────────────────────────────────

    def record_llm_usage(
        self,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
    ) -> None:
        """Accumulate LLM usage statistics across all steps."""
        self.total_llm_calls += 1
        self.total_input_tokens += input_tokens
        self.total_output_tokens += output_tokens
        self.total_cost_usd += cost_usd

    def record_tool_call(self) -> None:
        self.total_tool_calls += 1

    # ── AgentContext Derivation ───────────────────────────────────────────────

    def to_agent_context(
        self,
        project_id: str | None = None,
        goal_id: str | None = None,
        task_id: str | None = None,
        extra_metadata: dict[str, Any] | None = None,
    ) -> "AgentContext":
        """
        Derive a narrowed AgentContext from this WorkflowContext.

        Called by the engine for each agent node invocation.
        Allows per-agent scope narrowing without mutating the shared context.
        """
        from app.agents.base.agent_context import AgentContext

        return AgentContext(
            user_id=self.user_id,
            project_id=project_id or self.project_id,
            goal_id=goal_id or self.goal_id,
            task_id=task_id or self.task_id,
            conversation_id=self.conversation_id,
            request_id=self.request_id,
            metadata={
                "workflow_id": self.workflow_id,
                "workflow_name": self.workflow_name,
                "_tool_registry": self.tool_registry,
                **(extra_metadata or {}),
            },
        )

    # ── Serialization ─────────────────────────────────────────────────────────

    def to_snapshot(self) -> dict[str, Any]:
        """
        Return a JSON-serializable snapshot for checkpoint persistence.
        AI infrastructure references are excluded (non-serializable).
        """
        return self.model_dump(mode="json", exclude={"llm_service", "memory_manager", "tool_registry"})

    def execution_stats(self) -> dict[str, Any]:
        """Return a summary of execution statistics."""
        return {
            "total_llm_calls": self.total_llm_calls,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tool_calls": self.total_tool_calls,
            "total_cost_usd": round(self.total_cost_usd, 6),
        }

    def __repr__(self) -> str:
        return (
            f"<WorkflowContext workflow={self.workflow_name!r} "
            f"user={self.user_id!r} "
            f"project={self.project_id!r}>"
        )


# Avoid circular import — AgentContext is only imported inside to_agent_context()
from app.agents.base.agent_context import AgentContext  # noqa: E402, F401
