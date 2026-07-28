"""
tests/test_context_manager.py

Unit tests for OrchestratorContextManager.
Covers: build_agent_context, merge_agent_result (with/without token usage),
        scratch space, domain data setters, agent output accessors,
        mutation log, execution_stats.
"""

import pytest

from app.orchestrator.context_manager import OrchestratorContextManager
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_types import AgentType
from app.agents.base.agent_result import AgentResult
from app.workflow.workflow_context import WorkflowContext


USER_ID    = "user-cm-001"
PROJECT_ID = "proj-cm-001"
ORCH_ID    = "orch-cm-001"


@pytest.fixture
def wf_ctx():
    return WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        workflow_name="test",
    )


@pytest.fixture
def mgr(wf_ctx):
    return OrchestratorContextManager(context=wf_ctx, orchestration_id=ORCH_ID)


# ── build_agent_context ───────────────────────────────────────────────────────

def test_build_agent_context_returns_agent_context(mgr):
    ctx = mgr.build_agent_context(AgentType.GOAL_UNDERSTANDING)
    assert isinstance(ctx, AgentContext)
    assert ctx.user_id == USER_ID
    assert ctx.project_id == PROJECT_ID


def test_build_agent_context_includes_orchestration_id(mgr):
    ctx = mgr.build_agent_context(AgentType.GOAL_UNDERSTANDING)
    assert ctx.metadata.get("orchestration_id") == ORCH_ID


def test_build_agent_context_includes_agent_type(mgr):
    ctx = mgr.build_agent_context(AgentType.GOAL_UNDERSTANDING)
    assert ctx.metadata.get("agent_type") == AgentType.GOAL_UNDERSTANDING.value


def test_build_agent_context_override_project_id(mgr):
    ctx = mgr.build_agent_context(AgentType.GOAL_UNDERSTANDING, project_id="override")
    assert ctx.project_id == "override"


# ── merge_agent_result ────────────────────────────────────────────────────────

def test_merge_agent_result_stores_output(mgr):
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
        data={"tasks": [1, 2]},
    )
    mgr.merge_agent_result(AgentType.GOAL_UNDERSTANDING, result)
    output = mgr.get_agent_output(AgentType.GOAL_UNDERSTANDING)
    assert output == {"tasks": [1, 2]}


def test_merge_agent_result_with_token_usage(mgr, wf_ctx):
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
        metadata={"token_usage": {"input_tokens": 100, "output_tokens": 50, "cost_usd": 0.001}},
    )
    mgr.merge_agent_result(AgentType.GOAL_UNDERSTANDING, result)
    assert wf_ctx.total_llm_calls == 1
    assert wf_ctx.total_input_tokens == 100


def test_merge_agent_result_without_token_usage_does_not_increment(mgr, wf_ctx):
    result = AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
    )
    mgr.merge_agent_result(AgentType.GOAL_UNDERSTANDING, result)
    assert wf_ctx.total_llm_calls == 0


# ── has_agent_output ──────────────────────────────────────────────────────────

def test_has_agent_output_false_before_merge(mgr):
    assert mgr.has_agent_output(AgentType.GOAL_UNDERSTANDING) is False


def test_has_agent_output_true_after_merge(mgr):
    result = AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok")
    mgr.merge_agent_result(AgentType.GOAL_UNDERSTANDING, result)
    assert mgr.has_agent_output(AgentType.GOAL_UNDERSTANDING) is True


# ── all_agent_outputs ─────────────────────────────────────────────────────────

def test_all_agent_outputs_returns_dict(mgr):
    r1 = AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok", data={"a": 1})
    r2 = AgentResult.success_result(AgentType.TASK_DECOMPOSITION, "ok", data={"b": 2})
    mgr.merge_agent_result(AgentType.GOAL_UNDERSTANDING, r1)
    mgr.merge_agent_result(AgentType.TASK_DECOMPOSITION, r2)
    outputs = mgr.all_agent_outputs()
    assert "goal_understanding" in outputs
    assert "task_decomposition" in outputs


# ── Scratch space ─────────────────────────────────────────────────────────────

def test_set_and_get_scratch(mgr):
    mgr.set_scratch("my_key", {"data": 42})
    assert mgr.get_scratch("my_key") == {"data": 42}


def test_get_scratch_missing_returns_default(mgr):
    assert mgr.get_scratch("missing", default="fallback") == "fallback"


def test_has_scratch(mgr):
    assert mgr.has_scratch("key") is False
    mgr.set_scratch("key", "val")
    assert mgr.has_scratch("key") is True


def test_scratch_snapshot(mgr):
    mgr.set_scratch("a", 1)
    mgr.set_scratch("b", 2)
    snap = mgr.scratch_snapshot()
    assert snap == {"a": 1, "b": 2}


# ── Domain data setters ───────────────────────────────────────────────────────

def test_set_projects(mgr, wf_ctx):
    mgr.set_projects([{"id": "p1"}])
    assert wf_ctx.projects == [{"id": "p1"}]


def test_set_goals(mgr, wf_ctx):
    mgr.set_goals([{"id": "g1"}])
    assert wf_ctx.goals == [{"id": "g1"}]


def test_set_tasks(mgr, wf_ctx):
    mgr.set_tasks([{"id": "t1"}])
    assert wf_ctx.tasks == [{"id": "t1"}]


# ── Mutation log ──────────────────────────────────────────────────────────────

def test_mutation_log_grows_on_operations(mgr):
    mgr.set_scratch("k", "v")
    mgr.set_projects([])
    log = mgr.mutation_log()
    assert len(log) >= 2
    assert all("timestamp" in entry for entry in log)
    assert all("key" in entry for entry in log)


# ── execution_stats ───────────────────────────────────────────────────────────

def test_execution_stats_delegates_to_workflow_context(mgr, wf_ctx):
    stats = mgr.execution_stats()
    assert "total_llm_calls" in stats
