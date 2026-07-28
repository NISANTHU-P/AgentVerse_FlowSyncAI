"""
agent_context.py

AgentContext is the immutable request envelope passed to every agent.

Design principles:
  - Frozen Pydantic model — no agent can mutate the context it receives.
  - Carries all identifiers an agent might need to query the database
    or scope its LLM prompt.
  - metadata dict is the escape hatch for agent-specific extra data
    without breaking the shared interface.
  - request_id ties the agent execution back to the originating HTTP
    request for end-to-end tracing.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field, model_validator


def _new_uuid() -> str:
    return str(uuid.uuid4())


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class AgentContext(BaseModel):
    """
    Immutable context object passed to every agent invocation.

    Identifiers are all optional because different agents operate at
    different scopes:
      - Orchestrator: only user_id is guaranteed
      - Goal Understanding: user_id + project_id
      - Task Decomposition: user_id + project_id + goal_id
      - Time Estimation: user_id + project_id + goal_id + task_id
      - Reflection: only user_id (cross-project analysis)

    conversation_id links a chain of agent calls within one user session.
    request_id links back to the originating HTTP request.
    """

    model_config = {"frozen": True}  # Immutable after construction

    # ── Scope identifiers ─────────────────────────────────────────────────────
    user_id: str
    project_id: str | None = None
    goal_id: str | None = None
    task_id: str | None = None

    # ── Tracing identifiers ───────────────────────────────────────────────────
    conversation_id: str = Field(default_factory=_new_uuid)
    request_id: str = Field(default_factory=_new_uuid)

    # ── Temporal ──────────────────────────────────────────────────────────────
    timestamp: datetime = Field(default_factory=_utc_now)

    # ── Arbitrary agent-specific payload ─────────────────────────────────────
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_scope_hierarchy(self) -> AgentContext:
        """
        Enforce FK-like scope rules:
          - goal_id requires project_id
          - task_id requires goal_id (and therefore project_id)
        """
        if self.goal_id and not self.project_id:
            raise ValueError("goal_id requires project_id to be set.")
        if self.task_id and not self.goal_id:
            raise ValueError("task_id requires goal_id to be set.")
        return self

    def with_metadata(self, **kwargs: Any) -> AgentContext:
        """
        Return a new context with additional metadata merged in.
        Preserves immutability — returns a new instance.
        """
        return self.model_copy(
            update={"metadata": {**self.metadata, **kwargs}}
        )

    def narrow_to_task(
        self,
        project_id: str,
        goal_id: str,
        task_id: str,
    ) -> AgentContext:
        """
        Return a new context scoped down to a specific task.
        Used by the Orchestrator when fanning out to task-level agents.
        """
        return self.model_copy(
            update={
                "project_id": project_id,
                "goal_id": goal_id,
                "task_id": task_id,
            }
        )

    def __repr__(self) -> str:
        return (
            f"AgentContext("
            f"user={self.user_id!r}, "
            f"project={self.project_id!r}, "
            f"goal={self.goal_id!r}, "
            f"task={self.task_id!r}, "
            f"request={self.request_id!r})"
        )
