"""
tests/test_retry_manager.py

Unit tests for RetryManager and RetryPolicy.
Covers: should_retry, increment, next_delay, wait (mocked sleep),
        per-agent overrides, retry exhaustion, non-retryable statuses,
        delay calculation, NO_RETRY_POLICY, AGGRESSIVE_RETRY_POLICY.
"""

import pytest
from unittest.mock import patch, AsyncMock

from app.orchestrator.retry_manager import (
    RetryManager, RetryPolicy,
    DEFAULT_RETRY_POLICY, NO_RETRY_POLICY, AGGRESSIVE_RETRY_POLICY,
)
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType, AgentStatus


ORCH_ID = "orch-rm-001"
AGENT   = "goal_understanding"


def _result(status: AgentStatus) -> AgentResult:
    if status == AgentStatus.FAILED:
        return AgentResult.failure_result(AgentType.GOAL_UNDERSTANDING, "fail")
    if status == AgentStatus.TIMEOUT:
        return AgentResult.timeout_result(AgentType.GOAL_UNDERSTANDING, 60.0)
    return AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok")


# ── RetryPolicy ───────────────────────────────────────────────────────────────

def test_delay_for_attempt_1_is_zero():
    policy = RetryPolicy(base_delay_seconds=1.0, backoff_multiplier=2.0)
    assert policy.delay_for_attempt(1) == 0.0


def test_delay_for_attempt_2_is_base():
    policy = RetryPolicy(base_delay_seconds=1.0, backoff_multiplier=2.0)
    assert policy.delay_for_attempt(2) == 1.0


def test_delay_for_attempt_3_is_doubled():
    policy = RetryPolicy(base_delay_seconds=1.0, backoff_multiplier=2.0)
    assert policy.delay_for_attempt(3) == 2.0


def test_delay_capped_at_max():
    policy = RetryPolicy(base_delay_seconds=10.0, backoff_multiplier=10.0, max_delay_seconds=15.0)
    assert policy.delay_for_attempt(5) == 15.0


def test_is_retryable_failed():
    policy = DEFAULT_RETRY_POLICY
    assert policy.is_retryable(_result(AgentStatus.FAILED)) is True


def test_is_retryable_timeout():
    policy = DEFAULT_RETRY_POLICY
    assert policy.is_retryable(_result(AgentStatus.TIMEOUT)) is True


def test_is_retryable_success_is_false():
    policy = DEFAULT_RETRY_POLICY
    assert policy.is_retryable(_result(AgentStatus.SUCCESS)) is False


def test_has_attempts_remaining():
    policy = RetryPolicy(max_attempts=3)
    assert policy.has_attempts_remaining(1) is True
    assert policy.has_attempts_remaining(2) is True
    assert policy.has_attempts_remaining(3) is False


# ── RetryManager.should_retry ─────────────────────────────────────────────────

def test_should_retry_failed_within_limit():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.0))
    assert mgr.should_retry(AGENT, _result(AgentStatus.FAILED)) is True


def test_should_retry_timeout_within_limit():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.0))
    assert mgr.should_retry(AGENT, _result(AgentStatus.TIMEOUT)) is True


def test_should_retry_success_is_false():
    mgr = RetryManager(ORCH_ID, policy=DEFAULT_RETRY_POLICY)
    assert mgr.should_retry(AGENT, _result(AgentStatus.SUCCESS)) is False


def test_should_retry_exhausted_after_max_attempts():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(max_attempts=2, base_delay_seconds=0.0))
    mgr.increment(AGENT)  # attempt → 2
    assert mgr.should_retry(AGENT, _result(AgentStatus.FAILED)) is False


def test_no_retry_policy_never_retries():
    mgr = RetryManager(ORCH_ID, policy=NO_RETRY_POLICY)
    assert mgr.should_retry(AGENT, _result(AgentStatus.FAILED)) is False


# ── RetryManager.increment ────────────────────────────────────────────────────

def test_increment_starts_at_1():
    mgr = RetryManager(ORCH_ID)
    assert mgr.current_attempt(AGENT) == 1


def test_increment_returns_new_attempt():
    mgr = RetryManager(ORCH_ID)
    new_attempt = mgr.increment(AGENT)
    assert new_attempt == 2
    assert mgr.current_attempt(AGENT) == 2


def test_increment_multiple_times():
    mgr = RetryManager(ORCH_ID)
    mgr.increment(AGENT)
    mgr.increment(AGENT)
    assert mgr.current_attempt(AGENT) == 3


# ── RetryManager.next_delay ───────────────────────────────────────────────────

def test_next_delay_first_retry():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(base_delay_seconds=2.0, backoff_multiplier=2.0))
    # current_attempt=1, next=2 → delay = base = 2.0
    assert mgr.next_delay(AGENT) == 2.0


def test_next_delay_after_increment():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(base_delay_seconds=2.0, backoff_multiplier=2.0))
    mgr.increment(AGENT)  # attempt → 2
    # next=3 → delay = 2.0 * 2^1 = 4.0
    assert mgr.next_delay(AGENT) == 4.0


# ── RetryManager.wait ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_wait_calls_sleep_with_correct_delay():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(base_delay_seconds=1.0, backoff_multiplier=2.0))
    with patch("app.orchestrator.retry_manager.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        await mgr.wait(AGENT)
        mock_sleep.assert_called_once_with(1.0)


@pytest.mark.asyncio
async def test_wait_no_sleep_when_delay_is_zero():
    mgr = RetryManager(ORCH_ID, policy=RetryPolicy(base_delay_seconds=0.0))
    with patch("app.orchestrator.retry_manager.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        await mgr.wait(AGENT)
        mock_sleep.assert_not_called()


# ── Per-agent overrides ───────────────────────────────────────────────────────

def test_per_agent_override_policy():
    override = RetryPolicy(max_attempts=5, base_delay_seconds=0.0)
    mgr = RetryManager(
        ORCH_ID,
        policy=NO_RETRY_POLICY,
        agent_overrides={AGENT: override},
    )
    assert mgr.should_retry(AGENT, _result(AgentStatus.FAILED)) is True
    assert mgr.max_attempts_for(AGENT) == 5


def test_other_agent_uses_default_policy():
    override = RetryPolicy(max_attempts=5, base_delay_seconds=0.0)
    mgr = RetryManager(
        ORCH_ID,
        policy=NO_RETRY_POLICY,
        agent_overrides={AGENT: override},
    )
    other = "task_decomposition"
    assert mgr.should_retry(other, _result(AgentStatus.FAILED)) is False


# ── attempts_summary ──────────────────────────────────────────────────────────

def test_attempts_summary():
    mgr = RetryManager(ORCH_ID)
    mgr.increment(AGENT)
    mgr.increment(AGENT)
    summary = mgr.attempts_summary()
    assert summary[AGENT] == 3


# ── AGGRESSIVE_RETRY_POLICY ───────────────────────────────────────────────────

def test_aggressive_policy_allows_5_attempts():
    mgr = RetryManager(ORCH_ID, policy=AGGRESSIVE_RETRY_POLICY)
    for _ in range(4):
        mgr.increment(AGENT)
    assert mgr.should_retry(AGENT, _result(AgentStatus.FAILED)) is False
    assert mgr.current_attempt(AGENT) == 5
