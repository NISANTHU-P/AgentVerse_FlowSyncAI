"""
agent_selector.py

Selects which agents to invoke for a given orchestration request.

Supports four selection strategies, applied in priority order:
  1. STATIC    — explicit agent list provided by the caller
  2. RULE      — deterministic rules based on request intent and context
  3. LLM       — LLM-assisted selection for ambiguous or complex requests
  4. PRIORITY  — tier-based ordering of all registered agents

The selector is stateless — one instance is shared across the orchestrator.
It never executes agents; it only returns a list of AgentType values.

Selection result carries:
  - The ordered list of selected AgentType values
  - The strategy that was used
  - A human-readable rationale for each selection decision
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.agents.base.agent_types import AgentType, AgentTier, AGENT_TIER_MAP
from app.agents.base.agent_registry import AgentRegistry
from app.core.logging import get_logger

logger = get_logger(__name__)


class SelectionStrategy(str, Enum):
    STATIC   = "static"    # Caller-provided explicit list
    RULE     = "rule"      # Deterministic intent-based rules
    LLM      = "llm"       # LLM-assisted selection
    PRIORITY = "priority"  # All registered agents, tier-ordered


@dataclass(frozen=True)
class SelectionResult:
    """
    Output of the agent selection process.

    agents:    Ordered list of AgentType values to execute.
    strategy:  Which strategy produced this selection.
    rationale: Human-readable explanation of each selection decision.
    """
    agents: list[AgentType]
    strategy: SelectionStrategy
    rationale: dict[str, str] = field(default_factory=dict)

    def agent_names(self) -> list[str]:
        return [a.value for a in self.agents]

    def to_dict(self) -> dict[str, Any]:
        return {
            "agents": self.agent_names(),
            "strategy": self.strategy.value,
            "rationale": self.rationale,
        }


# ── Intent → Agent mapping for rule-based selection ──────────────────────────
# Maps intent keywords to the agents they activate.
# The Orchestrator sets intent on the OrchestrationRequest.

_INTENT_AGENT_MAP: dict[str, list[AgentType]] = {
    "plan_goal": [
        AgentType.GOAL_UNDERSTANDING,
        AgentType.TASK_DECOMPOSITION,
        AgentType.DEPENDENCY,
        AgentType.PRIORITY,
        AgentType.TIME_ESTIMATION,
    ],
    "schedule": [
        AgentType.SMART_SCHEDULER,
        AgentType.CALENDAR_INTEGRATION,
        AgentType.TIME_ESTIMATION,
    ],
    "focus": [
        AgentType.FOCUS_MANAGEMENT,
        AgentType.CONTEXT_RECOVERY,
        AgentType.NOTIFICATION_REMINDER,
    ],
    "review": [
        AgentType.PROGRESS_MONITORING,
        AgentType.RISK_PREDICTION,
        AgentType.REFLECTION,
        AgentType.PRODUCTIVITY_ANALYTICS,
    ],
    "research": [
        AgentType.RESEARCH_ASSISTANT,
        AgentType.DOCUMENTATION,
    ],
    "notify": [
        AgentType.NOTIFICATION_REMINDER,
    ],
    "analyse": [
        AgentType.PRODUCTIVITY_ANALYTICS,
        AgentType.HABIT_BEHAVIOR,
        AgentType.RISK_PREDICTION,
    ],
    "collaborate": [
        AgentType.TEAM_COLLABORATION,
        AgentType.COMMUNICATION,
    ],
    "chat": [
        AgentType.COMMUNICATION,
    ],
    "full_pipeline": [
        AgentType.GOAL_UNDERSTANDING,
        AgentType.TASK_DECOMPOSITION,
        AgentType.DEPENDENCY,
        AgentType.PRIORITY,
        AgentType.TIME_ESTIMATION,
        AgentType.SMART_SCHEDULER,
        AgentType.CALENDAR_INTEGRATION,
        AgentType.NOTIFICATION_REMINDER,
        AgentType.PROGRESS_MONITORING,
        AgentType.DOCUMENTATION,
        AgentType.REFLECTION,
    ],
}


# ── Context filter sets — module-level to avoid per-call allocation ───────────
_REQUIRES_PROJECT: frozenset[AgentType] = frozenset({
    AgentType.TASK_DECOMPOSITION, AgentType.DEPENDENCY,
    AgentType.PRIORITY, AgentType.TIME_ESTIMATION,
    AgentType.SMART_SCHEDULER, AgentType.CALENDAR_INTEGRATION,
    AgentType.PROGRESS_MONITORING, AgentType.RISK_PREDICTION,
})
_REQUIRES_GOAL: frozenset[AgentType] = frozenset({
    AgentType.TASK_DECOMPOSITION, AgentType.DEPENDENCY,
    AgentType.TIME_ESTIMATION,
})


class AgentSelector:
    """
    Stateless agent selector.

    Injected into the Orchestrator. Applies the appropriate strategy
    based on the request and returns a SelectionResult.
    """

    def __init__(self, agent_registry: AgentRegistry) -> None:
        self._registry = agent_registry

    # ── Primary Entry Point ───────────────────────────────────────────────────

    async def select(
        self,
        intent: str,
        *,
        explicit_agents: list[AgentType] | None = None,
        context_hints: dict[str, Any] | None = None,
        llm_service: Any | None = None,
        orchestration_id: str = "",
    ) -> SelectionResult:
        """
        Select agents for the given intent.

        Strategy priority:
          1. If explicit_agents is provided → STATIC
          2. If intent matches a rule → RULE
          3. If llm_service is provided → LLM
          4. Fallback → PRIORITY (all registered, tier-ordered)

        Args:
            intent:          User intent string (e.g., "plan_goal", "schedule").
            explicit_agents: Caller-provided override list.
            context_hints:   Extra context for rule/LLM selection.
            llm_service:     LLMService instance for LLM-assisted selection.
            orchestration_id: For logging correlation.
        """
        hints = context_hints or {}

        # ── Strategy 1: Static ────────────────────────────────────────────────
        if explicit_agents is not None:
            result = self._select_static(explicit_agents)
            logger.info(
                "Agent selection | strategy=static | orchestration=%s | agents=%s",
                orchestration_id, result.agent_names(),
            )
            return result

        # ── Strategy 2: Rule-based ────────────────────────────────────────────
        # Pass context_hints (not hints) so _select_by_rule can distinguish
        # "no hints provided" from "hints provided but empty".
        rule_result = self._select_by_rule(intent, context_hints)
        if rule_result is not None:
            logger.info(
                "Agent selection | strategy=rule | orchestration=%s | intent=%s | agents=%s",
                orchestration_id, intent, rule_result.agent_names(),
            )
            return rule_result

        # ── Strategy 3: LLM-assisted ──────────────────────────────────────────
        if llm_service is not None:
            llm_result = await self._select_by_llm(intent, hints, llm_service)
            if llm_result is not None:
                logger.info(
                    "Agent selection | strategy=llm | orchestration=%s | agents=%s",
                    orchestration_id, llm_result.agent_names(),
                )
                return llm_result

        # ── Strategy 4: Priority (fallback) ───────────────────────────────────
        priority_result = self._select_by_priority()
        logger.info(
            "Agent selection | strategy=priority | orchestration=%s | agents=%s",
            orchestration_id, priority_result.agent_names(),
        )
        return priority_result

    # ── Strategy Implementations ──────────────────────────────────────────────

    def _select_static(self, agents: list[AgentType]) -> SelectionResult:
        """Return the caller-provided list, filtering to registered agents only."""
        registered = [a for a in agents if self._registry.is_registered(a)]
        skipped = [a for a in agents if not self._registry.is_registered(a)]
        if skipped:
            logger.warning(
                "Static selection: skipping unregistered agents: %s",
                [a.value for a in skipped],
            )
        return SelectionResult(
            agents=registered,
            strategy=SelectionStrategy.STATIC,
            rationale={a.value: "explicitly requested" for a in registered},
        )

    def _select_by_rule(
        self,
        intent: str,
        context_hints: dict[str, Any] | None,
    ) -> SelectionResult | None:
        """
        Apply deterministic intent rules.
        Returns None if no rule matches the intent.

        Context filtering is only applied when context_hints is explicitly
        provided (not None). When context_hints is None, all registered
        agents matching the intent are returned without filtering.
        """
        # Exact match first
        agent_types = _INTENT_AGENT_MAP.get(intent)

        # Partial match: check if intent contains a known key
        if agent_types is None:
            for key, types in _INTENT_AGENT_MAP.items():
                if key in intent or intent in key:
                    agent_types = types
                    break

        if agent_types is None:
            return None

        # Filter to registered agents only
        registered = [a for a in agent_types if self._registry.is_registered(a)]

        # Apply context hints only when explicitly provided
        if context_hints is not None:
            filtered, rationale = self._apply_context_filter(registered, context_hints)
        else:
            filtered = registered
            rationale = {a.value: "selected by rule" for a in registered}

        return SelectionResult(
            agents=filtered,
            strategy=SelectionStrategy.RULE,
            rationale=rationale,
        )

    async def _select_by_llm(
        self,
        intent: str,
        hints: dict[str, Any],
        llm_service: Any,
    ) -> SelectionResult | None:
        """
        Ask the LLM to select agents from the registered set.
        Returns None if the LLM response cannot be parsed.
        """
        available = [a.value for a in self._registry.list_registered()]
        if not available:
            return None

        # Sanitise user-controlled input before embedding in the prompt.
        # Wrapping in delimiters prevents injected newlines from escaping
        # the user-data section and overwriting system instructions.
        from app.utils.helpers import sanitize_string
        safe_intent = sanitize_string(intent)[:500]
        safe_hints  = str({k: str(v)[:100] for k, v in hints.items()})[:300]

        prompt = (
            f"You are an AI orchestrator. Select the minimal set of agents needed "
            f"to handle this user intent.\n\n"
            f"<user_intent>{safe_intent}</user_intent>\n"
            f"<context_hints>{safe_hints}</context_hints>\n"
            f"Available agents: {available}\n\n"
            f"Return a JSON array of agent names from the available list only. "
            f"Example: [\"goal_understanding\", \"task_decomposition\"]\n"
            f"Return only the JSON array, no explanation."
        )

        try:
            response = await llm_service.complete_json(prompt)
            if not isinstance(response, list):
                return None

            selected: list[AgentType] = []
            rationale: dict[str, str] = {}
            for name in response:
                try:
                    agent_type = AgentType(name)
                    if self._registry.is_registered(agent_type):
                        selected.append(agent_type)
                        rationale[name] = "selected by LLM"
                except ValueError:
                    logger.warning("LLM returned unknown agent name: %s", name)

            if not selected:
                return None

            return SelectionResult(
                agents=selected,
                strategy=SelectionStrategy.LLM,
                rationale=rationale,
            )

        except Exception as exc:
            logger.warning("LLM agent selection failed: %s", exc)
            return None

    def _select_by_priority(self) -> SelectionResult:
        """
        Return all registered agents ordered by tier (Tier 0 → Tier 6).
        Used as the fallback strategy when no other strategy applies.
        """
        # Build O(1) lookup once; avoids O(N) list.index() inside the sort key
        tier_rank: dict[AgentTier, int] = {t: i for i, t in enumerate(AgentTier)}
        registered = self._registry.list_registered()

        def tier_key(agent_type: AgentType) -> int:
            tier = AGENT_TIER_MAP.get(agent_type)
            return tier_rank.get(tier, 99) if tier is not None else 99

        ordered = sorted(registered, key=tier_key)
        return SelectionResult(
            agents=ordered,
            strategy=SelectionStrategy.PRIORITY,
            rationale={a.value: f"tier={AGENT_TIER_MAP.get(a, 'unknown')}" for a in ordered},
        )

    # ── Context Filtering ─────────────────────────────────────────────────────

    def _apply_context_filter(
        self,
        agents: list[AgentType],
        hints: dict[str, Any],
    ) -> tuple[list[AgentType], dict[str, str]]:
        """
        Filter agents based on available context hints.

        Agents that require project_id/goal_id/task_id are skipped
        if those values are absent from hints.
        """
        has_project = bool(hints.get("project_id"))
        has_goal = bool(hints.get("goal_id"))

        filtered: list[AgentType] = []
        rationale: dict[str, str] = {}

        for agent in agents:
            if agent in _REQUIRES_GOAL and not has_goal:
                rationale[agent.value] = "skipped: goal_id not in context"
                logger.debug("Context filter: skipping %s (no goal_id)", agent.value)
                continue
            if agent in _REQUIRES_PROJECT and not has_project:
                rationale[agent.value] = "skipped: project_id not in context"
                logger.debug("Context filter: skipping %s (no project_id)", agent.value)
                continue
            filtered.append(agent)
            rationale[agent.value] = "selected by rule"

        return filtered, rationale
