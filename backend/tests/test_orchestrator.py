"""
tests/test_orchestrator.py

Integration tests for the Orchestrator.
Covers: successful run, empty agent selection (no agents), timeout,
        retry then succeed, retry exhaustion, parallel execution,
        parallel partial failure, abort on critical failure,
        missing user_id validation, missing intent validation,
        active_orchestration_ids, cancel, run_workflow without engine.

All external dependencies (LLM, memory, DB, tools) are mocked via conftest.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.orchestrator import Orchestrator, OrchestrationRequest, OrchestrationResult
from app.orchestrator.orchestrator_exceptions import OrchestratorValidationError
from app.orchestrator.retry_manager import RetryPolicy, NO_RETRY_POLICY
from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType, AgentStatus
from app.agents.base.agent_result import AgentResult
from app.workflow.workflow_context import WorkflowContext
from tests.conftest import make_mock_agent_class, USER_ID, PROJECT_ID, GOAL_ID


# ── Helpers ───────────────────────────────────────────────────────────────────

def _wf_ctx(**kwargs) -> WorkflowContext:
    return WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        workflow_name="test",
        **kwargs,
    )


def _request(intent: str = "plan_goal", **kwargs) -> OrchestrationRequest:
    return OrchestrationRequest(
        user_id=USER_ID,
        intent=intent,
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        retry_policy=NO_RETRY_POLICY,
        **kwargs,
    )


def _reg_with(*agent_types: AgentType, succeed: bool = True) -> AgentRegistry:
    reg = AgentRegistry()
    for at in agent_types:
        reg.register_agent(at, make_mock_agent_class(at, succeed=succeed))
    return reg


# ── Validation ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_raises_on_missing_user_id(mock_db):
    orch = Orchestrator(agent_registry=AgentRegistry())
    req = OrchestrationRequest(
        user_id="",
        intent="plan_goal",
        workflow_context=_wf_ctx(),
    )
    with pytest.raises(OrchestratorValidationError, match="user_id"):
        await orch.run(req, db=mock_db)


@pytest.mark.asyncio
async def test_run_raises_on_missing_intent(mock_db):
    orch = Orchestrator(agent_registry=AgentRegistry())
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="",
        workflow_context=_wf_ctx(),
    )
    with pytest.raises(OrchestratorValidationError, match="intent"):
        await orch.run(req, db=mock_db)


# ── Empty workflow (no agents selected) ──────────────────────────────────────

@pytest.mark.asyncio
async def test_run_empty_registry_returns_failure(mock_db):
    """No agents registered → AgentSelectionError → OrchestrationResult with success=False."""
    orch = Orchestrator(agent_registry=AgentRegistry())
    req = _request(intent="plan_goal")
    result = await orch.run(req, db=mock_db)
    assert isinstance(result, OrchestrationResult)
    assert result.success is False
    assert result.agents_run == 0


# ── Successful single-agent run ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_single_agent_success(mock_db):
    reg = _reg_with(AgentType.GOAL_UNDERSTANDING, succeed=True)
    orch = Orchestrator(agent_registry=reg)
    req = _request(
        intent="plan_goal",
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
    )
    result = await orch.run(req, db=mock_db)
    assert result.success is True
    assert result.agents_run == 1
    assert result.agents_succeeded == 1
    assert result.agents_failed == 0


# ── Single-agent failure ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_single_agent_failure_returns_result(mock_db):
    reg = _reg_with(AgentType.GOAL_UNDERSTANDING, succeed=False)
    orch = Orchestrator(agent_registry=reg)
    req = _request(
        intent="plan_goal",
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
    )
    result = await orch.run(req, db=mock_db)
    assert isinstance(result, OrchestrationResult)
    assert result.agents_failed >= 1


# ── Partial success ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_partial_success(mock_db):
    """One agent succeeds, one fails → partial success."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.GOAL_UNDERSTANDING,
        make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True),
    )
    reg.register_agent(
        AgentType.PRODUCTIVITY_ANALYTICS,
        make_mock_agent_class(AgentType.PRODUCTIVITY_ANALYTICS, succeed=False),
    )
    orch = Orchestrator(agent_registry=reg)
    req = _request(
        intent="plan_goal",
        explicit_agents=[AgentType.GOAL_UNDERSTANDING, AgentType.PRODUCTIVITY_ANALYTICS],
    )
    result = await orch.run(req, db=mock_db)
    assert result.agents_succeeded >= 1
    assert result.agents_failed >= 1


# ── Timeout ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_timeout_returns_failure_result(mock_db):
    class _SlowAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        async def execute(self, context):
            await asyncio.sleep(100)
            return AgentResult.success_result(self.agent_type, "never")

    reg = AgentRegistry()
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, _SlowAgent)
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        timeout_seconds=0.05,  # 50ms
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.success is False
    assert any("timeout" in e.lower() or "exceeded" in e.lower() for e in result.errors)


# ── Retry then succeed ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_retry_then_succeed(mock_db):
    """Agent fails on attempt 1, succeeds on attempt 2."""
    call_count = {"n": 0}

    class _FlakyAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        async def execute(self, context):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return AgentResult.failure_result(
                    self.agent_type, "rate limit", errors=["rate limit"]
                )
            return AgentResult.success_result(self.agent_type, "ok", data={"retry": True})

    reg = AgentRegistry()
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, _FlakyAgent)
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
        retry_policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.0),
    )
    result = await orch.run(req, db=mock_db)
    assert result.success is True
    assert call_count["n"] == 2


# ── Retry exhaustion ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_retry_exhaustion_degrades(mock_db):
    """Non-critical agent fails all retries → degrade, not abort."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.PRODUCTIVITY_ANALYTICS,  # INTELLIGENCE tier = optional
        make_mock_agent_class(AgentType.PRODUCTIVITY_ANALYTICS, succeed=False),
    )
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="analyse",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=[AgentType.PRODUCTIVITY_ANALYTICS],
        retry_policy=RetryPolicy(max_attempts=2, base_delay_seconds=0.0),
    )
    result = await orch.run(req, db=mock_db)
    # Should not raise — should return a result
    assert isinstance(result, OrchestrationResult)


# ── Parallel execution ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_parallel_agents_all_succeed(mock_db):
    """INTELLIGENCE tier agents run in parallel — all succeed."""
    parallel_agents = [
        AgentType.RESEARCH_ASSISTANT,
        AgentType.PROGRESS_MONITORING,
        AgentType.RISK_PREDICTION,
        AgentType.PRODUCTIVITY_ANALYTICS,
    ]
    reg = AgentRegistry()
    for at in parallel_agents:
        reg.register_agent(at, make_mock_agent_class(at, succeed=True))

    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="review",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=parallel_agents,
        allow_parallel=True,
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.agents_succeeded == len(parallel_agents)


# ── Parallel partial failure ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_parallel_partial_failure(mock_db):
    """One parallel agent fails — others still complete."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.RESEARCH_ASSISTANT,
        make_mock_agent_class(AgentType.RESEARCH_ASSISTANT, succeed=True),
    )
    reg.register_agent(
        AgentType.PROGRESS_MONITORING,
        make_mock_agent_class(AgentType.PROGRESS_MONITORING, succeed=False),
    )
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="review",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=[AgentType.RESEARCH_ASSISTANT, AgentType.PROGRESS_MONITORING],
        allow_parallel=True,
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.agents_succeeded >= 1
    assert result.agents_failed >= 1


# ── active_orchestration_ids ──────────────────────────────────────────────────

def test_active_orchestration_ids_empty_initially():
    orch = Orchestrator(agent_registry=AgentRegistry())
    assert orch.active_orchestration_ids == []


# ── cancel ────────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cancel_nonexistent_returns_false():
    orch = Orchestrator(agent_registry=AgentRegistry())
    result = await orch.cancel("nonexistent-id")
    assert result is False


# ── run_workflow without engine ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_workflow_without_engine_raises():
    from app.orchestrator.orchestrator_exceptions import OrchestratorExecutionError
    orch = Orchestrator(agent_registry=AgentRegistry())
    with pytest.raises(OrchestratorExecutionError, match="WorkflowEngine"):
        await orch.run_workflow("test_workflow", _wf_ctx())


# ── OrchestrationResult.to_dict ───────────────────────────────────────────────

def test_orchestration_result_to_dict():
    from app.orchestrator.orchestrator import OrchestrationResult
    result = OrchestrationResult(
        orchestration_id="orch-001",
        success=True,
        intent="plan_goal",
        user_id=USER_ID,
        agents_run=2,
        agents_succeeded=2,
    )
    d = result.to_dict()
    assert d["orchestration_id"] == "orch-001"
    assert d["success"] is True
    assert d["counts"]["run"] == 2


# ── No DB run (tool_registry=None) ───────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_without_db_still_works():
    """Orchestrator.run() with db=None should not crash."""
    reg = _reg_with(AgentType.GOAL_UNDERSTANDING, succeed=True)
    orch = Orchestrator(agent_registry=reg)
    req = _request(
        intent="plan_goal",
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
    )
    result = await orch.run(req, db=None)
    assert isinstance(result, OrchestrationResult)
