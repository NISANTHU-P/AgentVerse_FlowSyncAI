"""
workflow_planner.py

Generates execution plans from a list of selected agents.

An ExecutionPlan describes:
  - The ordered sequence of execution groups (steps).
  - Which agents run sequentially vs. in parallel.
  - Which agents are optional (can be skipped on failure).
  - Dependencies between agents (agent B requires agent A's output).

Design:
  - The planner is stateless — one instance shared across the orchestrator.
  - Plans are built from the AgentTier map: agents in the same tier
    with no inter-dependencies can run in parallel.
  - The planner supports dynamic plan mutation: insert_agent() and
    remove_agent() allow the Orchestrator to adjust the plan mid-run
    based on agent outputs (e.g., an agent signals next_agents).
  - No agent logic, no LLM calls, no I/O.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

from app.agents.base.agent_types import AgentType, AgentTier, AGENT_TIER_MAP
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Plan Step ─────────────────────────────────────────────────────────────────

@dataclass
class PlanStep:
    """
    A single step in an execution plan.

    A step may contain one agent (sequential) or multiple agents
    that can run in parallel (same tier, no inter-dependencies).
    """
    step_index: int
    agents: list[AgentType]
    is_parallel: bool = False
    is_optional: bool = False
    depends_on: list[str] = field(default_factory=list)  # step names of dependencies

    @property
    def agent_names(self) -> list[str]:
        return [a.value for a in self.agents]

    @property
    def is_single(self) -> bool:
        return len(self.agents) == 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_index": self.step_index,
            "agents": self.agent_names,
            "is_parallel": self.is_parallel,
            "is_optional": self.is_optional,
            "depends_on": self.depends_on,
        }


# ── Execution Plan ────────────────────────────────────────────────────────────

@dataclass
class ExecutionPlan:
    """
    Complete execution plan for one orchestration run.

    steps:         Ordered list of PlanStep objects.
    plan_id:       Unique identifier for this plan instance.
    total_agents:  Total number of agent invocations planned.
    """
    steps: list[PlanStep]
    plan_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def total_agents(self) -> int:
        return sum(len(s.agents) for s in self.steps)

    @property
    def parallel_groups(self) -> int:
        return sum(1 for s in self.steps if s.is_parallel)

    def all_agents(self) -> list[AgentType]:
        """Return a flat list of all agents in plan order."""
        result: list[AgentType] = []
        for step in self.steps:
            result.extend(step.agents)
        return result

    def all_agent_names(self) -> list[str]:
        return [a.value for a in self.all_agents()]

    def insert_agent(
        self,
        agent: AgentType,
        after: AgentType | None = None,
        optional: bool = True,
    ) -> None:
        """
        Dynamically insert an agent into the plan.

        If after is provided, insert immediately after that agent's step.
        Otherwise, append as a new final step.
        """
        new_step = PlanStep(
            step_index=len(self.steps),
            agents=[agent],
            is_optional=optional,
        )
        if after is None:
            self.steps.append(new_step)
            logger.debug("Plan: appended agent %s", agent.value)
            return

        for i, step in enumerate(self.steps):
            if after in step.agents:
                self.steps.insert(i + 1, new_step)
                self._reindex()
                logger.debug(
                    "Plan: inserted agent %s after %s", agent.value, after.value
                )
                return

        # after not found — append
        self.steps.append(new_step)
        logger.debug(
            "Plan: appended agent %s (after=%s not found)", agent.value, after.value
        )

    def remove_agent(self, agent: AgentType) -> bool:
        """
        Remove an agent from the plan.
        Returns True if the agent was found and removed.
        """
        for step in self.steps:
            if agent in step.agents:
                step.agents.remove(agent)
                if not step.agents:
                    self.steps.remove(step)
                    self._reindex()
                logger.debug("Plan: removed agent %s", agent.value)
                return True
        return False

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "total_agents": self.total_agents,
            "parallel_groups": self.parallel_groups,
            "steps": [s.to_dict() for s in self.steps],
        }

    def _reindex(self) -> None:
        for i, step in enumerate(self.steps):
            step.step_index = i

    def __repr__(self) -> str:
        return (
            f"<ExecutionPlan id={self.plan_id!r} "
            f"steps={len(self.steps)} "
            f"agents={self.total_agents}>"
        )


# ── Workflow Planner ──────────────────────────────────────────────────────────

# Agents that are always optional (pipeline continues if they fail)
_OPTIONAL_AGENTS: frozenset[AgentType] = frozenset({
    AgentType.RESEARCH_ASSISTANT,
    AgentType.HABIT_BEHAVIOR,
    AgentType.TEAM_COLLABORATION,
    AgentType.COMMUNICATION,
    AgentType.DOCUMENTATION,
    AgentType.REFLECTION,
    AgentType.PRODUCTIVITY_ANALYTICS,
})

# Agents that can run in parallel within their tier
_PARALLELIZABLE_TIERS: frozenset[AgentTier] = frozenset({
    AgentTier.INTELLIGENCE,
    AgentTier.LEARNING,
    AgentTier.REPORTING,
})


class WorkflowPlanner:
    """
    Stateless execution plan builder.

    Converts a SelectionResult (ordered list of AgentType) into an
    ExecutionPlan with sequential and parallel steps.

    Parallelization rules:
      - Agents in the same tier with no cross-dependencies run in parallel.
      - Only tiers in _PARALLELIZABLE_TIERS are parallelized.
      - All other tiers run sequentially (one agent per step).
    """

    def build_plan(
        self,
        agents: list[AgentType],
        *,
        allow_parallel: bool = True,
    ) -> ExecutionPlan:
        """
        Build an ExecutionPlan from an ordered list of AgentType values.

        Args:
            agents:         Ordered list from AgentSelector.
            allow_parallel: If False, all steps are sequential (useful for debugging).
        """
        if not agents:
            return ExecutionPlan(steps=[])

        steps: list[PlanStep] = []
        step_index = 0

        # Group agents by tier while preserving order
        tier_groups: list[tuple[AgentTier | None, list[AgentType]]] = []
        current_tier: AgentTier | None = None
        current_group: list[AgentType] = []

        for agent in agents:
            tier = AGENT_TIER_MAP.get(agent)
            if tier != current_tier:
                if current_group:
                    tier_groups.append((current_tier, current_group))
                current_tier = tier
                current_group = [agent]
            else:
                current_group.append(agent)
        if current_group:
            tier_groups.append((current_tier, current_group))

        # Convert tier groups to PlanSteps
        for tier, group in tier_groups:
            can_parallel = (
                allow_parallel
                and tier in _PARALLELIZABLE_TIERS
                and len(group) > 1
            )

            if can_parallel:
                step = PlanStep(
                    step_index=step_index,
                    agents=group,
                    is_parallel=True,
                    is_optional=all(a in _OPTIONAL_AGENTS for a in group),
                )
                steps.append(step)
                step_index += 1
            else:
                for agent in group:
                    step = PlanStep(
                        step_index=step_index,
                        agents=[agent],
                        is_parallel=False,
                        is_optional=agent in _OPTIONAL_AGENTS,
                    )
                    steps.append(step)
                    step_index += 1

        plan = ExecutionPlan(steps=steps)
        logger.info(
            "Execution plan built | steps=%d | agents=%d | parallel_groups=%d",
            len(steps), plan.total_agents, plan.parallel_groups,
        )
        return plan

    def build_minimal_plan(self, agents: list[AgentType]) -> ExecutionPlan:
        """
        Build a fully sequential plan with no parallelism.
        Used for debugging or when strict ordering is required.
        """
        return self.build_plan(agents, allow_parallel=False)

    def build_conditional_plan(
        self,
        agents: list[AgentType],
        conditions: dict[AgentType, list[AgentType]],
    ) -> ExecutionPlan:
        """
        Build a plan where certain agents are only included if their
        condition agents are present in the selection.

        conditions: {agent: [required_agents]} — agent is included only
                    if all required_agents are also in the selection set.
        """
        agent_set = set(agents)
        filtered = [
            a for a in agents
            if a not in conditions
            or all(req in agent_set for req in conditions[a])
        ]
        return self.build_plan(filtered)
