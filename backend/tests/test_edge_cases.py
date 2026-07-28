"""
tests/test_edge_cases.py

Edge-case tests for the AI orchestration pipeline.
Covers all 9 required edge cases:
  1.  Empty workflow (no agents selected)
  2.  Missing agent (unregistered AgentType)
  3.  Invalid AgentType string
  4.  Tool failure (tool returns ToolResult.fail)
  5.  Database failure (DB raises during agent execution)
  6.  Timeout (agent exceeds timeout)
  7.  Retry exhaustion (all retries fail)
  8.  Parallel agent failure (one of N parallel agents fails)
  9.  Partial success (some agents succeed, some fail)
  10. Malformed WorkflowContext (missing user_id)
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.orchestrator.orchestrator import Orchestrator, OrchestrationRequest, OrchestrationResult
from app.orchestrator.orchestrator_exceptions import OrchestratorValidationError
from app.orchestrator.retry_manager import RetryPolicy, NO_RETRY_POLICY
from app.orchestrator.agent_dispatcher import AgentDispatcher
from app.orchestrator.orchestrator_exceptions import AgentDispatchError
from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType, AgentStatus
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_context import AgentContext
from app.agents.base.exceptions import AgentExecutionException
from app.ai.tools.base_tool import ToolInput, ToolResult
from app.ai.tools.tool_registry import ToolRegistry
from app.workflow.workflow_context import WorkflowContext
from tests.conftest import make_mock_agent_class, USER_ID, PROJECT_ID, GOAL_ID


def _wf_ctx(**kwargs) -> WorkflowContext:
    return WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        workflow_name="edge_test",
        **kwargs,
    )


def _request(intent: str = "plan_goal", **kwargs) -> OrchestrationRequest:
    return OrchestrationRequest(
        user_id=USER_ID,
        intent=intent,
        workflow_context=_wf_ctx(),
        timeout_seconds=5.0,
        retry_policy=NO_RETRY_POLICY,
        **kwargs,
    )


# ── 1. Empty workflow ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_empty_workflow_no_agents_registered(mock_db):
    """No agents registered → AgentSelectionError → result.success=False."""
    orch = Orchestrator(agent_registry=AgentRegistry())
    result = await orch.run(_request(), db=mock_db)
    assert result.success is False
    assert result.agents_run == 0


@pytest.mark.asyncio
async def test_edge_empty_explicit_agents_list(mock_db):
    """explicit_agents=[] → no agents dispatched → success=False."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.GOAL_UNDERSTANDING,
        make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True),
    )
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        explicit_agents=[],  # empty override
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.success is False


# ── 2. Missing agent (unregistered) ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_dispatcher_raises_for_unregistered_agent(mock_db):
    reg = AgentRegistry()
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)
    ctx = AgentContext(user_id=USER_ID)
    with pytest.raises(AgentDispatchError, match="not registered"):
        await dispatcher.dispatch(AgentType.GOAL_UNDERSTANDING, ctx)


# ── 3. Invalid AgentType string ───────────────────────────────────────────────

def test_edge_invalid_agent_type_string():
    with pytest.raises(ValueError):
        AgentType("this_is_not_a_valid_agent_type_xyz")


# ── 4. Tool failure ───────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_tool_failure_agent_degrades_gracefully(mock_db):
    """Agent calls a tool that fails → agent catches it, returns degraded result."""
    failing_tool = MagicMock()
    failing_tool.name = "task.get_tasks"
    failing_tool.category = "task"
    failing_tool.required_permissions = []
    failing_tool.is_read_only = True
    failing_tool.run = AsyncMock(
        return_value=ToolResult.fail(error="DB connection lost", tool_name="task.get_tasks")
    )

    registry = ToolRegistry.get_instance()
    registry.register(failing_tool)

    class _ToolAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        async def execute(self, context: AgentContext) -> AgentResult:
            tool_reg = context.metadata.get("_tool_registry")
            if tool_reg:
                result = await tool_reg.execute("task.get_tasks", ToolInput(user_id=context.user_id))
                if not result.success:
                    self._warn(f"Tool failed: {result.error}")
            return AgentResult.success_result(
                agent_name=self.agent_type,
                message="Completed with degraded data",
                data={"tasks": []},
            )

    reg = AgentRegistry()
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, _ToolAgent)
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    # Agent should still succeed (degraded) — tool failure is non-fatal
    assert result.agents_run == 1


# ── 5. Database failure ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_db_failure_in_agent_returns_failure_result():
    """Agent's DB call raises → BaseAgent catches it → failure result."""
    class _DbAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        async def execute(self, context: AgentContext) -> AgentResult:
            db = self._require_db()
            await db.execute("SELECT 1")  # will raise
            return AgentResult.success_result(self.agent_type, "ok")

    broken_db = AsyncMock()
    broken_db.execute = AsyncMock(side_effect=Exception("DB connection refused"))
    broken_db.add = MagicMock()
    broken_db.flush = AsyncMock()

    agent = _DbAgent(db=broken_db)
    ctx = AgentContext(user_id=USER_ID)
    result = await agent.run(ctx)
    assert result.success is False
    assert "DB connection refused" in result.errors[0]


# ── 6. Timeout ────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_agent_timeout_returns_timeout_result():
    class _SlowAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        timeout = 0.01  # 10ms

        async def execute(self, context: AgentContext) -> AgentResult:
            await asyncio.sleep(100)
            return AgentResult.success_result(self.agent_type, "never")

    agent = _SlowAgent()
    ctx = AgentContext(user_id=USER_ID)
    result = await agent.run(ctx)
    assert result.status == AgentStatus.TIMEOUT
    assert result.success is False


@pytest.mark.asyncio
async def test_edge_orchestrator_timeout_returns_failure_result(mock_db):
    class _SlowAgent(make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)):
        async def execute(self, context: AgentContext) -> AgentResult:
            await asyncio.sleep(100)
            return AgentResult.success_result(self.agent_type, "never")

    reg = AgentRegistry()
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, _SlowAgent)
    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        timeout_seconds=0.05,
        explicit_agents=[AgentType.GOAL_UNDERSTANDING],
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.success is False
    assert any("timeout" in e.lower() or "exceeded" in e.lower() for e in result.errors)


# ── 7. Retry exhaustion ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_retry_exhaustion_non_critical_degrades(mock_db):
    """INTELLIGENCE tier (optional) agent fails all retries → degrade, not abort."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.PRODUCTIVITY_ANALYTICS,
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
    assert isinstance(result, OrchestrationResult)
    # Should not raise — should return a result with failure recorded
    assert result.agents_failed >= 1


# ── 8. Parallel agent failure ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_parallel_one_fails_others_complete(mock_db):
    """In a parallel step, one agent failing must not cancel the others."""
    reg = AgentRegistry()
    reg.register_agent(
        AgentType.RESEARCH_ASSISTANT,
        make_mock_agent_class(AgentType.RESEARCH_ASSISTANT, succeed=True),
    )
    reg.register_agent(
        AgentType.PROGRESS_MONITORING,
        make_mock_agent_class(AgentType.PROGRESS_MONITORING, succeed=False),
    )
    reg.register_agent(
        AgentType.RISK_PREDICTION,
        make_mock_agent_class(AgentType.RISK_PREDICTION, succeed=True),
    )

    orch = Orchestrator(agent_registry=reg)
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="review",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=[
            AgentType.RESEARCH_ASSISTANT,
            AgentType.PROGRESS_MONITORING,
            AgentType.RISK_PREDICTION,
        ],
        allow_parallel=True,
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.agents_succeeded >= 2
    assert result.agents_failed >= 1


# ── 9. Partial success ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_edge_partial_success_mixed_results(mock_db):
    """Sequential: first agent succeeds, second fails → partial success."""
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
    req = OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=_wf_ctx(),
        timeout_seconds=10.0,
        explicit_agents=[AgentType.GOAL_UNDERSTANDING, AgentType.PRODUCTIVITY_ANALYTICS],
        retry_policy=NO_RETRY_POLICY,
    )
    result = await orch.run(req, db=mock_db)
    assert result.agents_succeeded >= 1
    assert result.agents_failed >= 1


# ── 10. Malformed WorkflowContext ─────────────────────────────────────────────

def test_edge_malformed_workflow_context_missing_user_id():
    with pytest.raises(Exception):
        WorkflowContext(workflow_name="test")  # user_id required


def test_edge_malformed_workflow_context_missing_workflow_name():
    with pytest.raises(Exception):
        WorkflowContext(user_id=USER_ID)  # workflow_name required


def test_edge_workflow_context_require_llm_raises_without_injection():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    with pytest.raises(RuntimeError, match="LLMService"):
        ctx.require_llm()


def test_edge_workflow_context_require_tools_raises_without_injection():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    with pytest.raises(RuntimeError, match="ToolRegistry"):
        ctx.require_tools()
