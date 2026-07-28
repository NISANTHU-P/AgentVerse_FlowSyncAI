"""
decision_engine.py

Determines the execution plan, routing decisions, and fallback strategy
for a given orchestration request.

Responsibilities:
  - Analyse the user request and available context to produce a Decision.
  - Determine whether to run sequentially or in parallel.
  - Identify which agents are critical vs. optional.
  - Recommend a fallback strategy if critical agents fail.
  - Support dynamic re-planning mid-run based on agent outputs.
  - Optionally use the LLM for complex routing decisions.

Design:
  - Stateless — one instance shared across the orchestrator.
  - All synchronous methods are pure functions (no I/O).
  - LLM-assisted decisions are async and optional.
  - Decisions are logged at INFO level for full auditability.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.agents.base.agent_types import AgentType, AgentTier, AGENT_TIER_MAP
from app.agents.base.agent_result import AgentResult
from app.orchestrator.workflow_planner import ExecutionPlan, WorkflowPlanner
from app.orchestrator.agent_selector import SelectionResult
from app.orchestrator.failure_handler import FailureAnalysis, RecoveryAction
from app.core.logging import get_logger

logger = get_logger(__name__)


class FallbackStrategy(str, Enum):
    CONTINUE_DEGRADED = "continue_degraded"  # Skip failed agents, continue
    ABORT_ON_CRITICAL = "abort_on_critical"  # Abort if a critical agent fails
    RETRY_THEN_SKIP   = "retry_then_skip"    # Retry, then skip if exhausted
    ABORT_ALL         = "abort_all"          # Any failure aborts the run


@dataclass(frozen=True)
class OrchestrationDecision:
    """
    The complete decision for one orchestration run.

    Produced by DecisionEngine.decide() and consumed by the Orchestrator
    to drive the entire execution lifecycle.
    """
    plan: ExecutionPlan
    fallback_strategy: FallbackStrategy
    critical_agents: frozenset[AgentType]
    optional_agents: frozenset[AgentType]
    allow_partial_success: bool
    reasoning: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def is_critical(self, agent_type: AgentType) -> bool:
        return agent_type in self.critical_agents

    def is_optional(self, agent_type: AgentType) -> bool:
        return agent_type in self.optional_agents

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan.to_dict(),
            "fallback_strategy": self.fallback_strategy.value,
            "critical_agents": [a.value for a in self.critical_agents],
            "optional_agents": [a.value for a in self.optional_agents],
            "allow_partial_success": self.allow_partial_success,
            "reasoning": self.reasoning,
        }


# ── Critical agent tiers — failures here abort the run by default ─────────────
_CRITICAL_TIERS: frozenset[AgentTier] = frozenset({
    AgentTier.ORCHESTRATION,
    AgentTier.PLANNING,
})

# ── Optional agent tiers — failures here degrade gracefully ──────────────────
_OPTIONAL_TIERS: frozenset[AgentTier] = frozenset({
    AgentTier.INTELLIGENCE,
    AgentTier.LEARNING,
    AgentTier.REPORTING,
})


class DecisionEngine:
    """
    Stateless decision engine for the Orchestrator.

    Produces OrchestrationDecision from a SelectionResult and request context.
    Supports optional LLM-assisted routing for complex requests.
    """

    def __init__(self, planner: WorkflowPlanner) -> None:
        self._planner = planner

    # ── Primary Decision ──────────────────────────────────────────────────────

    def decide(
        self,
        selection: SelectionResult,
        *,
        intent: str = "",
        context_hints: dict[str, Any] | None = None,
        allow_parallel: bool = True,
    ) -> OrchestrationDecision:
        """
        Produce an OrchestrationDecision from a SelectionResult.

        Args:
            selection:      Output of AgentSelector.select().
            intent:         User intent string for strategy selection.
            context_hints:  Available context (project_id, goal_id, etc.).
            allow_parallel: Whether to allow parallel agent execution.
        """
        hints = context_hints or {}
        agents = selection.agents

        # Build execution plan
        plan = self._planner.build_plan(agents, allow_parallel=allow_parallel)

        # Classify agents as critical or optional
        critical, optional = self._classify_agents(agents)

        # Select fallback strategy based on intent and context
        fallback = self._select_fallback_strategy(intent, critical, hints)

        # Allow partial success when optional agents are present
        allow_partial = len(optional) > 0

        reasoning = (
            f"intent={intent!r} | "
            f"strategy={selection.strategy.value} | "
            f"agents={len(agents)} | "
            f"critical={len(critical)} | "
            f"optional={len(optional)} | "
            f"fallback={fallback.value}"
        )

        decision = OrchestrationDecision(
            plan=plan,
            fallback_strategy=fallback,
            critical_agents=critical,
            optional_agents=optional,
            allow_partial_success=allow_partial,
            reasoning=reasoning,
        )

        logger.info(
            "Decision made | orchestration | %s", reasoning
        )
        return decision

    # ── Dynamic Re-planning ───────────────────────────────────────────────────

    def replan_after_agent(
        self,
        decision: OrchestrationDecision,
        agent_type: AgentType,
        result: AgentResult,
    ) -> ExecutionPlan:
        """
        Optionally mutate the execution plan based on an agent's output.

        If the agent's result.next_agents list is non-empty, those agents
        are dynamically inserted into the plan after the current agent.

        Returns the (possibly mutated) plan.
        """
        if not result.next_agents:
            return decision.plan

        plan = decision.plan
        # Build the existing-agent set once (O(N)) instead of calling
        # plan.all_agents() inside the loop (O(N×M)).
        existing: set[AgentType] = set(plan.all_agents())
        for next_agent in result.next_agents:
            if next_agent not in existing:
                plan.insert_agent(next_agent, after=agent_type, optional=True)
                existing.add(next_agent)
                logger.info(
                    "Dynamic plan update | inserted agent=%s after=%s",
                    next_agent.value, agent_type.value,
                )

        return plan

    def decide_on_failure(
        self,
        decision: OrchestrationDecision,
        analysis: FailureAnalysis,
    ) -> RecoveryAction:
        """
        Determine the recovery action for a specific failure given the
        overall orchestration decision.

        Overrides the FailureHandler's recommendation when the agent
        is classified as critical.
        """
        agent_type_value = analysis.agent_name
        try:
            agent_type = AgentType(agent_type_value)
        except ValueError:
            return analysis.recovery_action

        if decision.is_critical(agent_type):
            if decision.fallback_strategy == FallbackStrategy.ABORT_ON_CRITICAL:
                # Only force ABORT when the failure is permanent (retry exhausted
                # or the failure handler already decided not to retry).
                # If the handler recommends RETRY, honour it — the agent gets
                # its retry attempts before we abort.
                if analysis.recovery_action != RecoveryAction.RETRY:
                    logger.warning(
                        "Critical agent failed | agent=%s | forcing ABORT",
                        agent_type_value,
                    )
                    return RecoveryAction.ABORT

        if decision.is_optional(agent_type):
            if analysis.recovery_action == RecoveryAction.ABORT:
                logger.info(
                    "Optional agent failed | agent=%s | downgrading ABORT → DEGRADE",
                    agent_type_value,
                )
                return RecoveryAction.DEGRADE

        return analysis.recovery_action

    # ── Async LLM-Assisted Decision ───────────────────────────────────────────

    async def decide_with_llm(
        self,
        selection: SelectionResult,
        intent: str,
        context_hints: dict[str, Any],
        llm_service: Any,
    ) -> OrchestrationDecision:
        """
        Use the LLM to refine the execution plan for complex requests.

        Falls back to the synchronous decide() if the LLM call fails.
        """
        try:
            # Sanitise user-controlled input before embedding in the prompt.
            from app.utils.helpers import sanitize_string
            safe_intent  = sanitize_string(intent)[:500]
            safe_agents  = selection.agent_names()
            safe_context = str({k: str(v)[:100] for k, v in context_hints.items()})[:300]

            prompt = (
                f"You are an AI orchestration engine. Given the following intent "
                f"and selected agents, determine:\n"
                f"1. Which agents are critical (failure aborts the run)?\n"
                f"2. Which agents are optional (failure degrades gracefully)?\n"
                f"3. What is the best fallback strategy?\n\n"
                f"<user_intent>{safe_intent}</user_intent>\n"
                f"Selected agents: {safe_agents}\n"
                f"<context>{safe_context}</context>\n\n"
                f"Return JSON: {{\n"
                f'  "critical_agents": ["agent_name", ...],\n'
                f'  "optional_agents": ["agent_name", ...],\n'
                f'  "fallback_strategy": "continue_degraded|abort_on_critical|retry_then_skip|abort_all",\n'
                f'  "reasoning": "one sentence"\n'
                f"}}"
            )
            response = await llm_service.complete_json(prompt)

            critical_names = response.get("critical_agents", [])
            optional_names = response.get("optional_agents", [])
            fallback_str = response.get("fallback_strategy", "continue_degraded")
            reasoning = response.get("reasoning", "LLM-assisted decision")

            critical: set[AgentType] = set()
            optional: set[AgentType] = set()
            for name in critical_names:
                try:
                    critical.add(AgentType(name))
                except ValueError:
                    pass
            for name in optional_names:
                try:
                    optional.add(AgentType(name))
                except ValueError:
                    pass

            try:
                fallback = FallbackStrategy(fallback_str)
            except ValueError:
                fallback = FallbackStrategy.CONTINUE_DEGRADED

            plan = self._planner.build_plan(selection.agents)

            logger.info(
                "LLM-assisted decision | intent=%s | critical=%d | optional=%d",
                intent, len(critical), len(optional),
            )
            return OrchestrationDecision(
                plan=plan,
                fallback_strategy=fallback,
                critical_agents=frozenset(critical),
                optional_agents=frozenset(optional),
                allow_partial_success=len(optional) > 0,
                reasoning=reasoning,
                metadata={"source": "llm"},
            )

        except Exception as exc:
            logger.warning(
                "LLM-assisted decision failed (%s), falling back to rule-based.", exc
            )
            return self.decide(selection, intent=intent, context_hints=context_hints)

    # ── Private ───────────────────────────────────────────────────────────────

    def _classify_agents(
        self,
        agents: list[AgentType],
    ) -> tuple[frozenset[AgentType], frozenset[AgentType]]:
        critical: set[AgentType] = set()
        optional: set[AgentType] = set()
        for agent in agents:
            tier = AGENT_TIER_MAP.get(agent)
            if tier in _CRITICAL_TIERS:
                critical.add(agent)
            elif tier in _OPTIONAL_TIERS:
                optional.add(agent)
            # SCHEDULING and EXECUTION tiers are neither critical nor optional
            # — they follow the fallback strategy without override
        return frozenset(critical), frozenset(optional)

    def _select_fallback_strategy(
        self,
        intent: str,
        critical_agents: frozenset[AgentType],
        hints: dict[str, Any],
    ) -> FallbackStrategy:
        if not critical_agents:
            return FallbackStrategy.CONTINUE_DEGRADED
        if intent in {"plan_goal", "full_pipeline"}:
            return FallbackStrategy.ABORT_ON_CRITICAL
        return FallbackStrategy.RETRY_THEN_SKIP
