"""
tests/test_agent_selector.py

Unit tests for AgentSelector.
Covers: static strategy, rule-based (exact + partial match), LLM strategy,
        priority fallback, context filtering (project_id / goal_id),
        unregistered agent filtering, LLM parse failure fallback.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.orchestrator.agent_selector import AgentSelector, SelectionStrategy
from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType
from tests.conftest import make_mock_agent_class


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def reg():
    r = AgentRegistry()
    # Register a broad set so rule-based selection has agents to return
    for agent_type in AgentType:
        r.register_agent(agent_type, make_mock_agent_class(agent_type))
    return r


@pytest.fixture
def selector(reg):
    return AgentSelector(reg)


@pytest.fixture
def empty_reg():
    return AgentRegistry()


@pytest.fixture
def empty_selector(empty_reg):
    return AgentSelector(empty_reg)


# ── Static strategy ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_static_strategy_returns_explicit_agents(selector):
    explicit = [AgentType.GOAL_UNDERSTANDING, AgentType.TASK_DECOMPOSITION]
    result = await selector.select("plan_goal", explicit_agents=explicit)
    assert result.strategy == SelectionStrategy.STATIC
    assert AgentType.GOAL_UNDERSTANDING in result.agents
    assert AgentType.TASK_DECOMPOSITION in result.agents


@pytest.mark.asyncio
async def test_static_strategy_filters_unregistered(empty_selector):
    explicit = [AgentType.GOAL_UNDERSTANDING]
    result = await empty_selector.select("plan_goal", explicit_agents=explicit)
    assert result.strategy == SelectionStrategy.STATIC
    assert result.agents == []  # not registered


# ── Rule-based strategy ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rule_exact_match_plan_goal(selector):
    result = await selector.select("plan_goal")
    assert result.strategy == SelectionStrategy.RULE
    assert AgentType.GOAL_UNDERSTANDING in result.agents


@pytest.mark.asyncio
async def test_rule_exact_match_schedule(selector):
    result = await selector.select("schedule")
    assert result.strategy == SelectionStrategy.RULE
    assert AgentType.SMART_SCHEDULER in result.agents


@pytest.mark.asyncio
async def test_rule_partial_match(selector):
    # "plan_goal_now" contains "plan_goal"
    result = await selector.select("plan_goal_now")
    assert result.strategy == SelectionStrategy.RULE


@pytest.mark.asyncio
async def test_rule_no_match_falls_through_to_priority(selector):
    result = await selector.select("completely_unknown_intent_xyz")
    assert result.strategy == SelectionStrategy.PRIORITY


# ── Context filtering ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_context_filter_removes_project_required_agents_when_no_project(selector):
    # TASK_DECOMPOSITION requires project_id
    result = await selector.select(
        "plan_goal",
        context_hints={"project_id": None, "goal_id": None},
    )
    assert AgentType.TASK_DECOMPOSITION not in result.agents


@pytest.mark.asyncio
async def test_context_filter_keeps_agents_when_project_present(selector):
    result = await selector.select(
        "plan_goal",
        context_hints={"project_id": "p1", "goal_id": "g1"},
    )
    # GOAL_UNDERSTANDING does not require project — should be present
    assert AgentType.GOAL_UNDERSTANDING in result.agents


@pytest.mark.asyncio
async def test_context_filter_removes_goal_required_agents_when_no_goal(selector):
    # TASK_DECOMPOSITION requires goal_id
    result = await selector.select(
        "plan_goal",
        context_hints={"project_id": "p1", "goal_id": None},
    )
    assert AgentType.TASK_DECOMPOSITION not in result.agents


# ── Priority fallback ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_priority_fallback_returns_all_registered(selector):
    result = await selector.select("unknown_intent_xyz")
    assert result.strategy == SelectionStrategy.PRIORITY
    assert len(result.agents) == len(AgentType)


@pytest.mark.asyncio
async def test_priority_fallback_empty_registry(empty_selector):
    result = await empty_selector.select("unknown_intent")
    assert result.strategy == SelectionStrategy.PRIORITY
    assert result.agents == []


# ── LLM strategy ─────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_llm_strategy_used_when_provided(selector):
    llm = MagicMock()
    llm.complete_json = AsyncMock(return_value=["goal_understanding"])
    result = await selector.select(
        "completely_unknown_xyz",
        llm_service=llm,
    )
    assert result.strategy == SelectionStrategy.LLM
    assert AgentType.GOAL_UNDERSTANDING in result.agents


@pytest.mark.asyncio
async def test_llm_strategy_falls_back_on_parse_failure(selector):
    llm = MagicMock()
    llm.complete_json = AsyncMock(return_value="not a list")
    result = await selector.select("completely_unknown_xyz", llm_service=llm)
    # Falls back to priority
    assert result.strategy == SelectionStrategy.PRIORITY


@pytest.mark.asyncio
async def test_llm_strategy_falls_back_on_exception(selector):
    llm = MagicMock()
    llm.complete_json = AsyncMock(side_effect=RuntimeError("LLM down"))
    result = await selector.select("completely_unknown_xyz", llm_service=llm)
    assert result.strategy == SelectionStrategy.PRIORITY


@pytest.mark.asyncio
async def test_llm_strategy_filters_unknown_agent_names(selector):
    llm = MagicMock()
    llm.complete_json = AsyncMock(return_value=["goal_understanding", "nonexistent_agent_xyz"])
    result = await selector.select("completely_unknown_xyz", llm_service=llm)
    assert AgentType.GOAL_UNDERSTANDING in result.agents
    assert all(a.value != "nonexistent_agent_xyz" for a in result.agents)


@pytest.mark.asyncio
async def test_llm_strategy_empty_result_falls_back(selector):
    llm = MagicMock()
    llm.complete_json = AsyncMock(return_value=[])
    result = await selector.select("completely_unknown_xyz", llm_service=llm)
    assert result.strategy == SelectionStrategy.PRIORITY


# ── SelectionResult helpers ───────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_selection_result_agent_names(selector):
    result = await selector.select("plan_goal")
    names = result.agent_names()
    assert all(isinstance(n, str) for n in names)


@pytest.mark.asyncio
async def test_selection_result_to_dict(selector):
    result = await selector.select("plan_goal")
    d = result.to_dict()
    assert "agents" in d
    assert "strategy" in d
    assert "rationale" in d
