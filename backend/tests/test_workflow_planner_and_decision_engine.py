"""
tests/test_workflow_planner_and_decision_engine.py

Unit tests for WorkflowPlanner and DecisionEngine.
Covers: empty plan, single agent, parallel grouping, sequential-only,
        insert_agent, remove_agent, DecisionEngine.decide,
        decide_on_failure, replan_after_agent, LLM fallback.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.orchestrator.workflow_planner import WorkflowPlanner, ExecutionPlan, PlanStep
from app.orchestrator.decision_engine import (
    DecisionEngine, FallbackStrategy, OrchestrationDecision,
)
from app.orchestrator.agent_selector import SelectionResult, SelectionStrategy
from app.orchestrator.failure_handler import FailureHandler, FailureAnalysis, FailureCategory, RecoveryAction
from app.agents.base.agent_types import AgentType, AgentTier
from app.agents.base.agent_result import AgentResult


# ── WorkflowPlanner ───────────────────────────────────────────────────────────

@pytest.fixture
def planner():
    return WorkflowPlanner()


def test_empty_agent_list_produces_empty_plan(planner):
    plan = planner.build_plan([])
    assert plan.total_agents == 0
    assert len(plan.steps) == 0


def test_single_agent_produces_one_step(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    assert plan.total_agents == 1
    assert len(plan.steps) == 1
    assert plan.steps[0].is_parallel is False


def test_same_tier_agents_grouped_parallel(planner):
    # INTELLIGENCE tier agents should be parallelized
    agents = [
        AgentType.RESEARCH_ASSISTANT,
        AgentType.PROGRESS_MONITORING,
        AgentType.RISK_PREDICTION,
        AgentType.PRODUCTIVITY_ANALYTICS,
    ]
    plan = planner.build_plan(agents, allow_parallel=True)
    # All four are INTELLIGENCE tier → one parallel step
    parallel_steps = [s for s in plan.steps if s.is_parallel]
    assert len(parallel_steps) == 1
    assert len(parallel_steps[0].agents) == 4


def test_allow_parallel_false_forces_sequential(planner):
    agents = [
        AgentType.RESEARCH_ASSISTANT,
        AgentType.PROGRESS_MONITORING,
    ]
    plan = planner.build_plan(agents, allow_parallel=False)
    for step in plan.steps:
        assert step.is_parallel is False


def test_different_tiers_produce_separate_steps(planner):
    agents = [
        AgentType.GOAL_UNDERSTANDING,   # PLANNING
        AgentType.SMART_SCHEDULER,      # SCHEDULING
    ]
    plan = planner.build_plan(agents)
    assert len(plan.steps) == 2


def test_build_minimal_plan_is_sequential(planner):
    agents = [AgentType.RESEARCH_ASSISTANT, AgentType.PROGRESS_MONITORING]
    plan = planner.build_minimal_plan(agents)
    for step in plan.steps:
        assert step.is_parallel is False


def test_all_agents_returns_flat_list(planner):
    agents = [AgentType.GOAL_UNDERSTANDING, AgentType.SMART_SCHEDULER]
    plan = planner.build_plan(agents)
    assert set(plan.all_agents()) == set(agents)


# ── ExecutionPlan.insert_agent ────────────────────────────────────────────────

def test_insert_agent_appends_when_no_after(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    plan.insert_agent(AgentType.REFLECTION)
    assert AgentType.REFLECTION in plan.all_agents()
    assert plan.steps[-1].agents[0] == AgentType.REFLECTION


def test_insert_agent_after_existing(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING, AgentType.SMART_SCHEDULER])
    plan.insert_agent(AgentType.REFLECTION, after=AgentType.GOAL_UNDERSTANDING)
    all_agents = plan.all_agents()
    goal_idx = all_agents.index(AgentType.GOAL_UNDERSTANDING)
    refl_idx = all_agents.index(AgentType.REFLECTION)
    assert refl_idx == goal_idx + 1


def test_insert_agent_after_not_found_appends(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    plan.insert_agent(AgentType.REFLECTION, after=AgentType.DOCUMENTATION)
    assert AgentType.REFLECTION in plan.all_agents()


# ── ExecutionPlan.remove_agent ────────────────────────────────────────────────

def test_remove_agent_returns_true(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    assert plan.remove_agent(AgentType.GOAL_UNDERSTANDING) is True
    assert AgentType.GOAL_UNDERSTANDING not in plan.all_agents()


def test_remove_agent_not_found_returns_false(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    assert plan.remove_agent(AgentType.REFLECTION) is False


def test_remove_agent_removes_empty_step(planner):
    plan = planner.build_plan([AgentType.GOAL_UNDERSTANDING])
    plan.remove_agent(AgentType.GOAL_UNDERSTANDING)
    assert len(plan.steps) == 0


# ── DecisionEngine.decide ─────────────────────────────────────────────────────

@pytest.fixture
def de(planner):
    return DecisionEngine(planner)


def _selection(agents: list[AgentType]) -> SelectionResult:
    return SelectionResult(
        agents=agents,
        strategy=SelectionStrategy.RULE,
        rationale={a.value: "test" for a in agents},
    )


def test_decide_produces_decision(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    assert isinstance(decision, OrchestrationDecision)
    assert decision.plan.total_agents == 1


def test_decide_classifies_planning_agents_as_critical(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING, AgentType.TASK_DECOMPOSITION])
    decision = de.decide(sel, intent="plan_goal")
    assert AgentType.GOAL_UNDERSTANDING in decision.critical_agents
    assert AgentType.TASK_DECOMPOSITION in decision.critical_agents


def test_decide_classifies_intelligence_agents_as_optional(de):
    sel = _selection([AgentType.PRODUCTIVITY_ANALYTICS, AgentType.HABIT_BEHAVIOR])
    decision = de.decide(sel, intent="analyse")
    assert AgentType.PRODUCTIVITY_ANALYTICS in decision.optional_agents


def test_decide_plan_goal_uses_abort_on_critical(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    assert decision.fallback_strategy == FallbackStrategy.ABORT_ON_CRITICAL


def test_decide_no_critical_agents_uses_continue_degraded(de):
    sel = _selection([AgentType.PRODUCTIVITY_ANALYTICS])
    decision = de.decide(sel, intent="analyse")
    assert decision.fallback_strategy == FallbackStrategy.CONTINUE_DEGRADED


def test_decide_allow_partial_success_when_optional_present(de):
    sel = _selection([AgentType.PRODUCTIVITY_ANALYTICS])
    decision = de.decide(sel, intent="analyse")
    assert decision.allow_partial_success is True


def test_is_critical_and_is_optional(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING, AgentType.PRODUCTIVITY_ANALYTICS])
    decision = de.decide(sel, intent="plan_goal")
    assert decision.is_critical(AgentType.GOAL_UNDERSTANDING) is True
    assert decision.is_optional(AgentType.PRODUCTIVITY_ANALYTICS) is True


# ── DecisionEngine.decide_on_failure ─────────────────────────────────────────

def test_decide_on_failure_critical_abort_on_critical_strategy(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    fh = FailureHandler()
    result = AgentResult.failure_result(AgentType.GOAL_UNDERSTANDING, "fail", errors=["fail"])
    analysis = fh.analyse(result, is_critical=True, retry_exhausted=True)
    action = de.decide_on_failure(decision, analysis)
    assert action == RecoveryAction.ABORT


def test_decide_on_failure_optional_downgrades_abort_to_degrade(de):
    sel = _selection([AgentType.PRODUCTIVITY_ANALYTICS])
    decision = de.decide(sel, intent="analyse")
    # Manually craft an analysis with ABORT action
    analysis = FailureAnalysis(
        agent_name=AgentType.PRODUCTIVITY_ANALYTICS.value,
        category=FailureCategory.UNEXPECTED,
        recovery_action=RecoveryAction.ABORT,
        reason="test",
        is_retryable=False,
        original_errors=["err"],
    )
    action = de.decide_on_failure(decision, analysis)
    assert action == RecoveryAction.DEGRADE


def test_decide_on_failure_unknown_agent_returns_original_action(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    analysis = FailureAnalysis(
        agent_name="nonexistent_agent",
        category=FailureCategory.UNEXPECTED,
        recovery_action=RecoveryAction.SKIP,
        reason="test",
        is_retryable=False,
        original_errors=[],
    )
    action = de.decide_on_failure(decision, analysis)
    assert action == RecoveryAction.SKIP


# ── DecisionEngine.replan_after_agent ────────────────────────────────────────

def test_replan_inserts_next_agents(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
        next_agents=[AgentType.REFLECTION],
    )
    plan = de.replan_after_agent(decision, AgentType.GOAL_UNDERSTANDING, result)
    assert AgentType.REFLECTION in plan.all_agents()


def test_replan_no_next_agents_returns_same_plan(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    decision = de.decide(sel, intent="plan_goal")
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
    )
    plan = de.replan_after_agent(decision, AgentType.GOAL_UNDERSTANDING, result)
    assert plan is decision.plan


def test_replan_does_not_duplicate_existing_agent(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING, AgentType.REFLECTION])
    decision = de.decide(sel, intent="plan_goal")
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
        next_agents=[AgentType.REFLECTION],  # already in plan
    )
    plan = de.replan_after_agent(decision, AgentType.GOAL_UNDERSTANDING, result)
    assert plan.all_agents().count(AgentType.REFLECTION) == 1


# ── DecisionEngine.decide_with_llm ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_decide_with_llm_success(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    llm = MagicMock()
    llm.complete_json = AsyncMock(return_value={
        "critical_agents": ["goal_understanding"],
        "optional_agents": [],
        "fallback_strategy": "abort_on_critical",
        "reasoning": "LLM says so",
    })
    decision = await de.decide_with_llm(sel, "plan_goal", {}, llm)
    assert isinstance(decision, OrchestrationDecision)
    assert decision.reasoning == "LLM says so"


@pytest.mark.asyncio
async def test_decide_with_llm_falls_back_on_error(de):
    sel = _selection([AgentType.GOAL_UNDERSTANDING])
    llm = MagicMock()
    llm.complete_json = AsyncMock(side_effect=RuntimeError("LLM down"))
    decision = await de.decide_with_llm(sel, "plan_goal", {}, llm)
    # Falls back to rule-based decide()
    assert isinstance(decision, OrchestrationDecision)
