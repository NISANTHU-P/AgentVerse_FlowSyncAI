"""
tests/test_workflow_context.py

Unit tests for WorkflowContext.
Covers: construction, inject_ai, require_*, store/get agent output,
        record_llm_usage, to_agent_context, to_snapshot, execution_stats,
        malformed context (missing user_id).
"""

import pytest
from unittest.mock import MagicMock

from app.workflow.workflow_context import WorkflowContext
from app.agents.base.agent_context import AgentContext


USER_ID    = "user-wf-001"
PROJECT_ID = "proj-wf-001"


# ── Construction ──────────────────────────────────────────────────────────────

def test_workflow_context_defaults():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    assert ctx.user_id == USER_ID
    assert ctx.project_id is None
    assert ctx.goal_id is None
    assert ctx.task_id is None
    assert ctx.agent_outputs == {}
    assert ctx.total_llm_calls == 0


def test_workflow_context_with_all_ids():
    ctx = WorkflowContext(
        user_id=USER_ID,
        project_id="p1",
        goal_id="g1",
        task_id="t1",
        workflow_name="full",
    )
    assert ctx.project_id == "p1"
    assert ctx.goal_id == "g1"
    assert ctx.task_id == "t1"


def test_workflow_context_missing_user_id_raises():
    with pytest.raises(Exception):
        WorkflowContext(workflow_name="test")  # user_id is required


# ── AI Infrastructure ─────────────────────────────────────────────────────────

def test_require_llm_raises_when_not_injected():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    with pytest.raises(RuntimeError, match="LLMService"):
        ctx.require_llm()


def test_require_memory_raises_when_not_injected():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    with pytest.raises(RuntimeError, match="MemoryManager"):
        ctx.require_memory()


def test_require_tools_raises_when_not_injected():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    with pytest.raises(RuntimeError, match="ToolRegistry"):
        ctx.require_tools()


def test_inject_ai_sets_all_three():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    llm = MagicMock()
    mem = MagicMock()
    tools = MagicMock()
    ctx.inject_ai(llm_service=llm, memory_manager=mem, tool_registry=tools)
    assert ctx.require_llm() is llm
    assert ctx.require_memory() is mem
    assert ctx.require_tools() is tools


# ── Agent Output Management ───────────────────────────────────────────────────

def test_store_and_get_agent_output():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    ctx.store_agent_output("goal_understanding", {"tasks": [1, 2, 3]})
    out = ctx.get_agent_output("goal_understanding")
    assert out == {"tasks": [1, 2, 3]}


def test_get_agent_output_missing_returns_none():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    assert ctx.get_agent_output("nonexistent") is None


def test_store_agent_output_overwrites():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    ctx.store_agent_output("step", {"v": 1})
    ctx.store_agent_output("step", {"v": 2})
    assert ctx.get_agent_output("step") == {"v": 2}


# ── LLM Usage Accumulation ────────────────────────────────────────────────────

def test_record_llm_usage_accumulates():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    ctx.record_llm_usage(input_tokens=100, output_tokens=50, cost_usd=0.001)
    ctx.record_llm_usage(input_tokens=200, output_tokens=100, cost_usd=0.002)
    assert ctx.total_llm_calls == 2
    assert ctx.total_input_tokens == 300
    assert ctx.total_output_tokens == 150
    assert abs(ctx.total_cost_usd - 0.003) < 1e-9


def test_record_tool_call():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    ctx.record_tool_call()
    ctx.record_tool_call()
    assert ctx.total_tool_calls == 2


# ── AgentContext Derivation ───────────────────────────────────────────────────

def test_to_agent_context_inherits_ids():
    ctx = WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        workflow_name="test",
    )
    agent_ctx = ctx.to_agent_context()
    assert isinstance(agent_ctx, AgentContext)
    assert agent_ctx.user_id == USER_ID
    assert agent_ctx.project_id == PROJECT_ID


def test_to_agent_context_override_ids():
    ctx = WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        workflow_name="test",
    )
    agent_ctx = ctx.to_agent_context(project_id="override-proj")
    assert agent_ctx.project_id == "override-proj"


def test_to_agent_context_includes_workflow_metadata():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="my_workflow")
    agent_ctx = ctx.to_agent_context()
    assert agent_ctx.metadata.get("workflow_name") == "my_workflow"


def test_to_agent_context_extra_metadata():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    agent_ctx = ctx.to_agent_context(extra_metadata={"orch_id": "abc"})
    assert agent_ctx.metadata.get("orch_id") == "abc"


# ── Serialization ─────────────────────────────────────────────────────────────

def test_to_snapshot_excludes_ai_infra():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    ctx.inject_ai(MagicMock(), MagicMock(), MagicMock())
    snap = ctx.to_snapshot()
    assert "llm_service" not in snap
    assert "memory_manager" not in snap
    assert "tool_registry" not in snap
    assert snap["user_id"] == USER_ID


def test_execution_stats_structure():
    ctx = WorkflowContext(user_id=USER_ID, workflow_name="test")
    stats = ctx.execution_stats()
    assert "total_llm_calls" in stats
    assert "total_input_tokens" in stats
    assert "total_output_tokens" in stats
    assert "total_tool_calls" in stats
    assert "total_cost_usd" in stats
