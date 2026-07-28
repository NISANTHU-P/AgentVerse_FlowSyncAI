"""
tests/test_base_agent.py

Unit tests for BaseAgent lifecycle.
Covers: success path, validation failure, execution exception,
        unexpected exception, timeout, cleanup always runs,
        DB persistence (mocked), warning accumulation,
        _require_db / _require_memory guards.
"""

import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.base.base_agent import BaseAgent
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType, AgentStatus
from app.agents.base.exceptions import (
    AgentValidationException,
    AgentExecutionException,
    AgentTimeoutException,
)
from tests.conftest import USER_ID, PROJECT_ID, GOAL_ID, TASK_ID


# ── Concrete agent helpers ────────────────────────────────────────────────────

def _make_agent(
    succeed: bool = True,
    raise_exc: Exception | None = None,
    timeout_seconds: float = 5.0,
    with_warning: bool = False,
    cleanup_raises: bool = False,
    validate_raises: bool = False,
    next_agents: list[AgentType] | None = None,
):
    class _Agent(BaseAgent):
        agent_type = AgentType.GOAL_UNDERSTANDING
        description = "test"
        timeout = timeout_seconds

        async def validate(self, context: AgentContext) -> None:
            if validate_raises:
                raise AgentValidationException(self.agent_type, "bad context")

        async def execute(self, context: AgentContext) -> AgentResult:
            if raise_exc is not None:
                raise raise_exc
            if with_warning:
                self._warn("non-fatal warning")
            if succeed:
                return AgentResult.success_result(
                    agent_name=self.agent_type,
                    message="ok",
                    data={"x": 1},
                    next_agents=next_agents or [],
                )
            return AgentResult.failure_result(
                agent_name=self.agent_type,
                message="fail",
                errors=["fail"],
            )

        async def cleanup(self) -> None:
            if cleanup_raises:
                raise RuntimeError("cleanup boom")

    return _Agent


@pytest.fixture
def ctx():
    return AgentContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
    )


# ── Success path ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_success(ctx):
    agent = _make_agent(succeed=True)()
    result = await agent.run(ctx)
    assert result.success is True
    assert result.status == AgentStatus.SUCCESS
    assert result.data == {"x": 1}
    assert result.execution_time >= 0.0


@pytest.mark.asyncio
async def test_run_success_with_next_agents(ctx):
    agent = _make_agent(succeed=True, next_agents=[AgentType.TASK_DECOMPOSITION])()
    result = await agent.run(ctx)
    assert AgentType.TASK_DECOMPOSITION in result.next_agents


# ── Warning accumulation ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_with_warning_sets_partial_status(ctx):
    agent = _make_agent(succeed=True, with_warning=True)()
    result = await agent.run(ctx)
    assert result.success is True
    assert result.status == AgentStatus.PARTIAL
    assert "non-fatal warning" in result.warnings


# ── Validation failure ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_validation_failure_returns_failed_result(ctx):
    agent = _make_agent(validate_raises=True)()
    result = await agent.run(ctx)
    assert result.success is False
    assert result.status == AgentStatus.FAILED
    assert "bad context" in result.errors[0]


# ── Execution exception ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_agent_execution_exception(ctx):
    exc = AgentExecutionException(AgentType.GOAL_UNDERSTANDING, "LLM failed")
    agent = _make_agent(raise_exc=exc)()
    result = await agent.run(ctx)
    assert result.success is False
    assert result.status == AgentStatus.FAILED
    assert "LLM failed" in result.errors[0]


@pytest.mark.asyncio
async def test_run_unexpected_exception_returns_failure(ctx):
    agent = _make_agent(raise_exc=RuntimeError("unexpected boom"))()
    result = await agent.run(ctx)
    assert result.success is False
    assert result.status == AgentStatus.FAILED
    assert "unexpected boom" in result.errors[0]


# ── Timeout ───────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_timeout_returns_timeout_result(ctx):
    class _SlowAgent(BaseAgent):
        agent_type = AgentType.GOAL_UNDERSTANDING
        description = "slow"
        timeout = 0.01  # 10ms

        async def execute(self, context: AgentContext) -> AgentResult:
            await asyncio.sleep(10)  # will be cancelled
            return AgentResult.success_result(self.agent_type, "never")

    agent = _SlowAgent()
    result = await agent.run(ctx)
    assert result.success is False
    assert result.status == AgentStatus.TIMEOUT


# ── Cleanup always runs ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_cleanup_runs_even_on_failure(ctx):
    cleanup_called = []

    class _Agent(BaseAgent):
        agent_type = AgentType.GOAL_UNDERSTANDING
        description = "test"
        timeout = 5.0

        async def execute(self, context: AgentContext) -> AgentResult:
            raise RuntimeError("boom")

        async def cleanup(self) -> None:
            cleanup_called.append(True)

    agent = _Agent()
    await agent.run(ctx)
    assert cleanup_called == [True]


@pytest.mark.asyncio
async def test_cleanup_exception_does_not_affect_result(ctx):
    agent = _make_agent(succeed=True, cleanup_raises=True)()
    result = await agent.run(ctx)
    # Result should still be success — cleanup errors are non-fatal
    assert result.success is True


# ── DB persistence ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_persist_log_called_when_db_present(ctx, mock_db):
    agent = _make_agent(succeed=True)(db=mock_db)
    with patch.object(agent, "_persist_log", new_callable=AsyncMock) as mock_persist:
        await agent.run(ctx)
        mock_persist.assert_called_once()


@pytest.mark.asyncio
async def test_persist_log_not_called_when_no_db(ctx):
    agent = _make_agent(succeed=True)()
    with patch.object(agent, "_persist_log", new_callable=AsyncMock) as mock_persist:
        await agent.run(ctx)
        mock_persist.assert_not_called()


@pytest.mark.asyncio
async def test_persist_log_failure_does_not_raise(ctx, mock_db):
    mock_db.flush = AsyncMock(side_effect=Exception("DB down"))
    agent = _make_agent(succeed=True)(db=mock_db)
    result = await agent.run(ctx)
    # DB failure in _persist_log must not affect the returned result
    assert result.success is True


# ── _require_db / _require_memory ─────────────────────────────────────────────

@pytest.mark.asyncio
async def test_require_db_raises_when_no_db(ctx):
    class _Agent(BaseAgent):
        agent_type = AgentType.GOAL_UNDERSTANDING
        description = "test"
        timeout = 5.0

        async def execute(self, context: AgentContext) -> AgentResult:
            self._require_db()
            return AgentResult.success_result(self.agent_type, "ok")

    agent = _Agent()
    result = await agent.run(ctx)
    assert result.success is False
    assert "Database session" in result.errors[0]


@pytest.mark.asyncio
async def test_require_memory_raises_when_no_memory(ctx):
    class _Agent(BaseAgent):
        agent_type = AgentType.GOAL_UNDERSTANDING
        description = "test"
        timeout = 5.0

        async def execute(self, context: AgentContext) -> AgentResult:
            self._require_memory()
            return AgentResult.success_result(self.agent_type, "ok")

    agent = _Agent()
    result = await agent.run(ctx)
    assert result.success is False
    assert "Memory backend" in result.errors[0]


# ── AgentResult factory methods ───────────────────────────────────────────────

def test_success_result_factory():
    r = AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok", data={"k": "v"})
    assert r.success is True
    assert r.status == AgentStatus.SUCCESS
    assert r.data == {"k": "v"}


def test_failure_result_factory():
    r = AgentResult.failure_result(AgentType.GOAL_UNDERSTANDING, "fail", errors=["e1"])
    assert r.success is False
    assert r.status == AgentStatus.FAILED
    assert "e1" in r.errors


def test_timeout_result_factory():
    r = AgentResult.timeout_result(AgentType.GOAL_UNDERSTANDING, 30.0)
    assert r.success is False
    assert r.status == AgentStatus.TIMEOUT


def test_skipped_result_factory():
    r = AgentResult.skipped_result(AgentType.GOAL_UNDERSTANDING, "no context")
    assert r.success is True
    assert r.status == AgentStatus.SKIPPED


def test_add_warning_changes_status_to_partial():
    r = AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok")
    r.add_warning("watch out")
    assert r.status == AgentStatus.PARTIAL
    assert "watch out" in r.warnings
