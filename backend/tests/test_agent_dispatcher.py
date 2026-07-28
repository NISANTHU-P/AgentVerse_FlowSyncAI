"""
tests/test_agent_dispatcher.py

Unit tests for AgentDispatcher.
Covers: single dispatch success, single dispatch failure,
        unregistered agent raises AgentDispatchError,
        instantiation failure raises AgentDispatchError,
        parallel dispatch (all succeed, partial failure),
        empty parallel dispatch, event emission, with_db / with_memory.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock

from app.orchestrator.agent_dispatcher import AgentDispatcher
from app.orchestrator.orchestrator_exceptions import AgentDispatchError
from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType
from app.agents.base.agent_result import AgentResult
from app.agents.base.exceptions import AgentExecutionException
from tests.conftest import make_mock_agent_class, USER_ID, PROJECT_ID


ORCH_ID = "orch-disp-001"


@pytest.fixture
def reg():
    return AgentRegistry()


@pytest.fixture
def context():
    from app.agents.base.agent_context import AgentContext
    return AgentContext(user_id=USER_ID, project_id=PROJECT_ID)


# ── Single dispatch — success ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_success(reg, context, mock_db):
    cls = make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True)
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, cls)
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)

    result = await dispatcher.dispatch(
        AgentType.GOAL_UNDERSTANDING, context, orchestration_id=ORCH_ID
    )
    assert result.success is True
    assert result.agent_name == AgentType.GOAL_UNDERSTANDING.value


# ── Single dispatch — failure ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_failure(reg, context, mock_db):
    cls = make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=False)
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, cls)
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)

    result = await dispatcher.dispatch(
        AgentType.GOAL_UNDERSTANDING, context, orchestration_id=ORCH_ID
    )
    assert result.success is False


# ── Unregistered agent ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_unregistered_raises(reg, context, mock_db):
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)
    with pytest.raises(AgentDispatchError, match="not registered"):
        await dispatcher.dispatch(
            AgentType.GOAL_UNDERSTANDING, context, orchestration_id=ORCH_ID
        )


# ── Instantiation failure ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_instantiation_failure_raises(reg, context, mock_db):
    class _BrokenAgent:
        def __init__(self, **kwargs):
            raise RuntimeError("Cannot instantiate")

    reg._registry[AgentType.GOAL_UNDERSTANDING] = _BrokenAgent  # type: ignore
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)

    with pytest.raises(AgentDispatchError, match="Failed to instantiate"):
        await dispatcher.dispatch(
            AgentType.GOAL_UNDERSTANDING, context, orchestration_id=ORCH_ID
        )


# ── Event emission ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_emits_started_and_completed_events(reg, context, mock_db):
    cls = make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True)
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, cls)
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)

    emitted = []
    result = await dispatcher.dispatch(
        AgentType.GOAL_UNDERSTANDING, context,
        orchestration_id=ORCH_ID,
        emit=emitted.append,
    )
    assert result.success is True
    event_types = [type(e).__name__ for e in emitted]
    assert "AgentStartedEvent" in event_types
    assert "AgentCompletedEvent" in event_types


@pytest.mark.asyncio
async def test_dispatch_emits_failed_event_on_failure(reg, context, mock_db):
    cls = make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=False)
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, cls)
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)

    emitted = []
    await dispatcher.dispatch(
        AgentType.GOAL_UNDERSTANDING, context,
        orchestration_id=ORCH_ID,
        emit=emitted.append,
    )
    event_types = [type(e).__name__ for e in emitted]
    assert "AgentFailedEvent" in event_types


# ── Parallel dispatch ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_dispatch_parallel_all_succeed(reg, context, mock_db):
    for agent_type in [AgentType.GOAL_UNDERSTANDING, AgentType.TASK_DECOMPOSITION]:
        cls = make_mock_agent_class(agent_type, succeed=True)
        reg.register_agent(agent_type, cls)

    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)
    results = await dispatcher.dispatch_parallel(
        [AgentType.GOAL_UNDERSTANDING, AgentType.TASK_DECOMPOSITION],
        context,
        orchestration_id=ORCH_ID,
    )
    assert len(results) == 2
    assert all(r.success for r in results.values())


@pytest.mark.asyncio
async def test_dispatch_parallel_partial_failure(reg, context, mock_db):
    reg.register_agent(
        AgentType.GOAL_UNDERSTANDING,
        make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True),
    )
    reg.register_agent(
        AgentType.TASK_DECOMPOSITION,
        make_mock_agent_class(AgentType.TASK_DECOMPOSITION, succeed=False),
    )
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)
    results = await dispatcher.dispatch_parallel(
        [AgentType.GOAL_UNDERSTANDING, AgentType.TASK_DECOMPOSITION],
        context,
        orchestration_id=ORCH_ID,
    )
    assert results[AgentType.GOAL_UNDERSTANDING].success is True
    assert results[AgentType.TASK_DECOMPOSITION].success is False


@pytest.mark.asyncio
async def test_dispatch_parallel_empty_returns_empty_dict(reg, context, mock_db):
    dispatcher = AgentDispatcher(agent_registry=reg, db=mock_db)
    results = await dispatcher.dispatch_parallel([], context)
    assert results == {}


# ── with_db / with_memory ─────────────────────────────────────────────────────

def test_with_db_returns_new_dispatcher(reg, mock_db):
    dispatcher = AgentDispatcher(agent_registry=reg)
    new_dispatcher = dispatcher.with_db(mock_db)
    assert new_dispatcher is not dispatcher
    assert new_dispatcher._db is mock_db


def test_with_memory_returns_new_dispatcher(reg):
    dispatcher = AgentDispatcher(agent_registry=reg)
    memory = MagicMock()
    new_dispatcher = dispatcher.with_memory(memory)
    assert new_dispatcher is not dispatcher
    assert new_dispatcher._memory is memory
