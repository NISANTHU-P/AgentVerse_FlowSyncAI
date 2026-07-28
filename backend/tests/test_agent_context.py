"""
tests/test_agent_context.py

Unit tests for AgentContext.
Covers: construction, scope hierarchy validation (goal requires project,
        task requires goal), with_metadata, narrow_to_task, immutability,
        auto-generated IDs.
"""

import pytest
from pydantic import ValidationError

from app.agents.base.agent_context import AgentContext


USER_ID    = "user-ctx-001"
PROJECT_ID = "proj-ctx-001"
GOAL_ID    = "goal-ctx-001"
TASK_ID    = "task-ctx-001"


# ── Construction ──────────────────────────────────────────────────────────────

def test_minimal_context_only_user_id():
    ctx = AgentContext(user_id=USER_ID)
    assert ctx.user_id == USER_ID
    assert ctx.project_id is None
    assert ctx.goal_id is None
    assert ctx.task_id is None


def test_full_context():
    ctx = AgentContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
    )
    assert ctx.task_id == TASK_ID


def test_auto_generated_ids():
    ctx1 = AgentContext(user_id=USER_ID)
    ctx2 = AgentContext(user_id=USER_ID)
    assert ctx1.request_id != ctx2.request_id
    assert ctx1.conversation_id != ctx2.conversation_id


# ── Scope hierarchy validation ────────────────────────────────────────────────

def test_goal_without_project_raises():
    with pytest.raises(ValidationError, match="goal_id requires project_id"):
        AgentContext(user_id=USER_ID, goal_id=GOAL_ID)


def test_task_without_goal_raises():
    with pytest.raises(ValidationError, match="task_id requires goal_id"):
        AgentContext(user_id=USER_ID, project_id=PROJECT_ID, task_id=TASK_ID)


def test_task_without_project_raises():
    with pytest.raises(ValidationError):
        AgentContext(user_id=USER_ID, task_id=TASK_ID)


def test_valid_full_hierarchy():
    ctx = AgentContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
    )
    assert ctx.task_id == TASK_ID


# ── Immutability ──────────────────────────────────────────────────────────────

def test_context_is_frozen():
    ctx = AgentContext(user_id=USER_ID)
    with pytest.raises(Exception):  # ValidationError or TypeError
        ctx.user_id = "other"  # type: ignore


# ── with_metadata ─────────────────────────────────────────────────────────────

def test_with_metadata_returns_new_instance():
    ctx = AgentContext(user_id=USER_ID)
    new_ctx = ctx.with_metadata(key="value")
    assert new_ctx is not ctx
    assert new_ctx.metadata["key"] == "value"


def test_with_metadata_merges_existing():
    ctx = AgentContext(user_id=USER_ID, metadata={"existing": 1})
    new_ctx = ctx.with_metadata(new_key="new_val")
    assert new_ctx.metadata["existing"] == 1
    assert new_ctx.metadata["new_key"] == "new_val"


def test_with_metadata_does_not_mutate_original():
    ctx = AgentContext(user_id=USER_ID)
    ctx.with_metadata(key="value")
    assert "key" not in ctx.metadata


# ── narrow_to_task ────────────────────────────────────────────────────────────

def test_narrow_to_task():
    ctx = AgentContext(user_id=USER_ID)
    narrowed = ctx.narrow_to_task(
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
    )
    assert narrowed.project_id == PROJECT_ID
    assert narrowed.goal_id == GOAL_ID
    assert narrowed.task_id == TASK_ID
    assert narrowed.user_id == USER_ID


def test_narrow_to_task_does_not_mutate_original():
    ctx = AgentContext(user_id=USER_ID)
    ctx.narrow_to_task(PROJECT_ID, GOAL_ID, TASK_ID)
    assert ctx.project_id is None


# ── metadata ──────────────────────────────────────────────────────────────────

def test_metadata_default_is_empty():
    ctx = AgentContext(user_id=USER_ID)
    assert ctx.metadata == {}


def test_metadata_custom():
    ctx = AgentContext(user_id=USER_ID, metadata={"key": "val"})
    assert ctx.metadata["key"] == "val"
