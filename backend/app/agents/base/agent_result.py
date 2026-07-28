"""
agent_result.py

AgentResult is the standardized response envelope returned by every agent.

Design principles:
  - Every agent returns exactly this shape — the Orchestrator never
    needs to know the internal structure of an agent to process its output.
  - next_agents allows agents to signal which agents should run next,
    enabling dynamic pipeline construction by the Orchestrator.
  - Factory class methods (success / failure) eliminate boilerplate
    in every agent's execute() implementation.
  - The model is NOT frozen — the Orchestrator may enrich results
    (e.g., append warnings) before returning to the caller.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field

from app.agents.base.agent_types import AgentType, AgentStatus


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


def _agent_name_str(agent_name: "str | AgentType") -> str:
    """Return the canonical string name for an agent.

    In Python 3.10, str(AgentType.X) returns 'AgentType.X' rather than
    the enum value 'x'. Using .value ensures consistent behaviour across
    Python versions.
    """
    if isinstance(agent_name, AgentType):
        return agent_name.value
    return str(agent_name)


class AgentResult(BaseModel):
    """
    Standardized response envelope for every agent execution.

    Fields:
      success         — True only when status is SUCCESS
      agent_name      — Which agent produced this result
      execution_time  — Wall-clock seconds (set by BaseAgent automatically)
      status          — AgentStatus enum value
      message         — Human-readable summary of what happened
      data            — Agent-specific output payload (free-form dict)
      warnings        — Non-fatal issues encountered during execution
      errors          — Fatal issues (populated when success=False)
      next_agents     — Agents the Orchestrator should invoke next
      metadata        — Tracing and diagnostic information
    """

    success: bool
    agent_name: str
    execution_time: float = 0.0
    status: AgentStatus
    message: str
    data: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    next_agents: list[AgentType] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utc_now)

    # ── Factory Methods ───────────────────────────────────────────────────────

    @classmethod
    def success_result(
        cls,
        agent_name: str | AgentType,
        message: str,
        data: dict[str, Any] | None = None,
        next_agents: list[AgentType] | None = None,
        warnings: list[str] | None = None,
        execution_time: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AgentResult:
        """Build a successful result. Use this in every agent's execute()."""
        return cls(
            success=True,
            agent_name=_agent_name_str(agent_name),
            execution_time=execution_time,
            status=AgentStatus.SUCCESS if not warnings else AgentStatus.PARTIAL,
            message=message,
            data=data or {},
            warnings=warnings or [],
            errors=[],
            next_agents=next_agents or [],
            metadata=metadata or {},
        )

    @classmethod
    def failure_result(
        cls,
        agent_name: str | AgentType,
        message: str,
        errors: list[str] | None = None,
        execution_time: float = 0.0,
        metadata: dict[str, Any] | None = None,
    ) -> AgentResult:
        """Build a failure result. Use this in BaseAgent's exception handlers."""
        return cls(
            success=False,
            agent_name=_agent_name_str(agent_name),
            execution_time=execution_time,
            status=AgentStatus.FAILED,
            message=message,
            data={},
            warnings=[],
            errors=errors or [message],
            next_agents=[],
            metadata=metadata or {},
        )

    @classmethod
    def timeout_result(
        cls,
        agent_name: str | AgentType,
        timeout_seconds: float,
        execution_time: float = 0.0,
    ) -> AgentResult:
        """Build a timeout result for agents that exceed their time limit."""
        return cls(
            success=False,
            agent_name=_agent_name_str(agent_name),
            execution_time=execution_time,
            status=AgentStatus.TIMEOUT,
            message=f"Agent exceeded timeout of {timeout_seconds}s.",
            data={},
            warnings=[],
            errors=[f"Timeout after {timeout_seconds}s"],
            next_agents=[],
            metadata={"timeout_seconds": timeout_seconds},
        )

    @classmethod
    def skipped_result(
        cls,
        agent_name: str | AgentType,
        reason: str,
    ) -> AgentResult:
        """Build a skipped result when the Orchestrator bypasses an agent."""
        return cls(
            success=True,
            agent_name=_agent_name_str(agent_name),
            execution_time=0.0,
            status=AgentStatus.SKIPPED,
            message=reason,
            data={},
            warnings=[],
            errors=[],
            next_agents=[],
            metadata={},
        )

    # ── Helpers ───────────────────────────────────────────────────────────────

    def add_warning(self, warning: str) -> None:
        self.warnings.append(warning)
        if self.status == AgentStatus.SUCCESS:
            self.status = AgentStatus.PARTIAL

    def add_next_agent(self, agent: AgentType) -> None:
        if agent not in self.next_agents:
            self.next_agents.append(agent)

    def to_log_summary(self) -> str:
        """Compact one-line summary for AgentLog.output_summary."""
        return (
            f"status={self.status} | "
            f"time={self.execution_time:.3f}s | "
            f"warnings={len(self.warnings)} | "
            f"errors={len(self.errors)} | "
            f"message={self.message!r}"
        )

    def __repr__(self) -> str:
        return (
            f"AgentResult("
            f"agent={self.agent_name!r}, "
            f"status={self.status}, "
            f"success={self.success}, "
            f"time={self.execution_time:.3f}s)"
        )
