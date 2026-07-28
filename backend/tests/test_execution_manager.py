"""
tests/test_execution_manager.py

Unit tests for ExecutionManager.
Covers: record_start, record_completion, record_failure, record_skip,
        finish, counts, to_summary, get_record, get_result, failed_agents,
        completed_agents, will_retry flag.
"""

import pytest

from app.orchestrator.execution_manager import ExecutionManager, AgentExecutionStatus
from app.agents.base.agent_types import AgentType
from app.agents.base.agent_result import AgentResult


ORCH_ID = "orch-em-001"


@pytest.fixture
def em():
    return ExecutionManager(orchestration_id=ORCH_ID)


@pytest.fixture
def ok_result():
    return AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="ok",
        data={"x": 1},
    )


@pytest.fixture
def fail_result():
    return AgentResult.failure_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="fail",
        errors=["fail"],
    )


# ── Initial state ─────────────────────────────────────────────────────────────

def test_initial_counts_are_zero(em):
    assert em.total_agents == 0
    assert em.completed_count == 0
    assert em.failed_count == 0
    assert em.skipped_count == 0
    assert em.running_count == 0


# ── record_start ──────────────────────────────────────────────────────────────

def test_record_start_creates_running_record(em):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    assert em.total_agents == 1
    assert em.running_count == 1
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert record is not None
    assert record.status == AgentExecutionStatus.RUNNING
    assert record.attempt == 1


def test_record_start_multiple_agents(em):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_start(AgentType.TASK_DECOMPOSITION, attempt=1)
    assert em.total_agents == 2
    assert em.running_count == 2


# ── record_completion ─────────────────────────────────────────────────────────

def test_record_completion_transitions_to_completed(em, ok_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_completion(AgentType.GOAL_UNDERSTANDING, ok_result)
    assert em.completed_count == 1
    assert em.running_count == 0
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert record.status == AgentExecutionStatus.COMPLETED
    assert record.result is ok_result


def test_record_completion_sets_execution_time(em, ok_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_completion(AgentType.GOAL_UNDERSTANDING, ok_result)
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    # execution_time_seconds is computed from started_at → finished_at
    assert record.execution_time_seconds >= 0.0


# ── record_failure ────────────────────────────────────────────────────────────

def test_record_failure_transitions_to_failed(em, fail_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_failure(AgentType.GOAL_UNDERSTANDING, fail_result)
    assert em.failed_count == 1
    assert em.running_count == 0
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert record.status == AgentExecutionStatus.FAILED


def test_record_failure_will_retry_sets_retrying(em, fail_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_failure(AgentType.GOAL_UNDERSTANDING, fail_result, will_retry=True)
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert record.status == AgentExecutionStatus.RETRYING


def test_record_failure_accumulates_errors(em, fail_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_failure(AgentType.GOAL_UNDERSTANDING, fail_result)
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert "fail" in record.errors


# ── record_skip ───────────────────────────────────────────────────────────────

def test_record_skip_transitions_to_skipped(em):
    em.record_skip(AgentType.GOAL_UNDERSTANDING, reason="no context")
    assert em.skipped_count == 1
    record = em.get_record(AgentType.GOAL_UNDERSTANDING)
    assert record.status == AgentExecutionStatus.SKIPPED
    assert record.skip_reason == "no context"


# ── finish ────────────────────────────────────────────────────────────────────

def test_finish_sets_finished_at(em):
    em.finish()
    summary = em.to_summary()
    assert summary["finished_at"] is not None


# ── Accessors ─────────────────────────────────────────────────────────────────

def test_get_result_returns_none_for_missing(em):
    assert em.get_result(AgentType.GOAL_UNDERSTANDING) is None


def test_get_result_returns_result_after_completion(em, ok_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_completion(AgentType.GOAL_UNDERSTANDING, ok_result)
    assert em.get_result(AgentType.GOAL_UNDERSTANDING) is ok_result


def test_failed_agents_list(em, fail_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_failure(AgentType.GOAL_UNDERSTANDING, fail_result)
    assert "goal_understanding" in em.failed_agents()


def test_completed_agents_list(em, ok_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_completion(AgentType.GOAL_UNDERSTANDING, ok_result)
    assert "goal_understanding" in em.completed_agents()


# ── to_summary ────────────────────────────────────────────────────────────────

def test_to_summary_structure(em, ok_result, fail_result):
    em.record_start(AgentType.GOAL_UNDERSTANDING, attempt=1)
    em.record_completion(AgentType.GOAL_UNDERSTANDING, ok_result)
    em.record_start(AgentType.TASK_DECOMPOSITION, attempt=1)
    em.record_failure(AgentType.TASK_DECOMPOSITION, fail_result)
    em.finish()

    summary = em.to_summary()
    assert summary["orchestration_id"] == ORCH_ID
    assert summary["counts"]["total"] == 2
    assert summary["counts"]["completed"] == 1
    assert summary["counts"]["failed"] == 1
    assert "goal_understanding" in summary["agents"]
    assert "task_decomposition" in summary["agents"]


# ── elapsed_seconds ───────────────────────────────────────────────────────────

def test_elapsed_seconds_is_positive(em):
    assert em.elapsed_seconds >= 0.0
