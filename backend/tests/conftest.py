"""
tests/conftest.py

Shared pytest fixtures for the entire test suite.

All external dependencies (DB, LLM, memory, vector store, tools) are mocked
here so every test is deterministic and requires no live services.
"""

from __future__ import annotations

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType, AgentStatus
from app.ai.tools.base_tool import ToolInput, ToolResult
from app.ai.tools.tool_registry import ToolRegistry
from app.orchestrator.execution_manager import ExecutionManager
from app.orchestrator.retry_manager import RetryManager, RetryPolicy, NO_RETRY_POLICY
from app.orchestrator.failure_handler import FailureHandler
from app.orchestrator.decision_engine import DecisionEngine
from app.orchestrator.workflow_planner import WorkflowPlanner
from app.orchestrator.context_manager import OrchestratorContextManager
from app.orchestrator.agent_dispatcher import AgentDispatcher
from app.orchestrator.orchestrator import Orchestrator, OrchestrationRequest
from app.workflow.workflow_context import WorkflowContext


# ── IDs ───────────────────────────────────────────────────────────────────────

USER_ID    = "user-test-001"
PROJECT_ID = "proj-test-001"
GOAL_ID    = "goal-test-001"
TASK_ID    = "task-test-001"
ORCH_ID    = "orch-test-001"


# ── DB / Session ──────────────────────────────────────────────────────────────

@pytest.fixture
def mock_db():
    """Async SQLAlchemy session mock."""
    db = AsyncMock()
    db.add = MagicMock()
    db.flush = AsyncMock()
    db.commit = AsyncMock()
    db.rollback = AsyncMock()
    return db


# ── LLM / Memory / Vector Store ───────────────────────────────────────────────

@pytest.fixture
def mock_llm_service():
    svc = MagicMock()
    svc.complete = AsyncMock()
    svc.complete_json = AsyncMock(return_value={})
    svc.prompt_manager = MagicMock()
    svc.prompt_manager.build_inline_prompt = MagicMock(return_value="mock-prompt")
    return svc


@pytest.fixture
def mock_memory_manager():
    mem = MagicMock()
    mem.remember_user = MagicMock()
    mem.remember_assistant = MagicMock()
    mem.store_long_term = AsyncMock()
    mem.search = AsyncMock(return_value=[])
    return mem


@pytest.fixture
def mock_vector_store():
    vs = MagicMock()
    vs.add = AsyncMock()
    vs.search = AsyncMock(return_value=[])
    vs.delete = AsyncMock()
    return vs


# ── Tool Registry ─────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def reset_tool_registry():
    """Reset the ToolRegistry singleton before every test."""
    ToolRegistry.reset()
    yield
    ToolRegistry.reset()


@pytest.fixture
def tool_registry():
    return ToolRegistry.get_instance()


@pytest.fixture
def mock_tool():
    """A mock BaseTool that always succeeds."""
    tool = MagicMock()
    tool.name = "mock.tool"
    tool.category = "mock"
    tool.required_permissions = []
    tool.is_read_only = True
    tool.run = AsyncMock(return_value=ToolResult.ok(data={"result": "ok"}, tool_name="mock.tool"))
    return tool


# ── Agent Registry ────────────────────────────────────────────────────────────

@pytest.fixture
def fresh_registry():
    """An empty AgentRegistry (not the module-level singleton)."""
    return AgentRegistry()


# ── Contexts ──────────────────────────────────────────────────────────────────

@pytest.fixture
def agent_context():
    return AgentContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
    )


@pytest.fixture
def minimal_agent_context():
    """Context with only user_id — no project/goal/task."""
    return AgentContext(user_id=USER_ID)


@pytest.fixture
def workflow_context():
    return WorkflowContext(
        user_id=USER_ID,
        project_id=PROJECT_ID,
        goal_id=GOAL_ID,
        task_id=TASK_ID,
        workflow_name="test_workflow",
    )


# ── AgentResult helpers ───────────────────────────────────────────────────────

@pytest.fixture
def success_result():
    return AgentResult.success_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="Done",
        data={"key": "value"},
    )


@pytest.fixture
def failure_result():
    return AgentResult.failure_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="Something went wrong",
        errors=["Something went wrong"],
    )


@pytest.fixture
def timeout_result():
    return AgentResult.timeout_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        timeout_seconds=60.0,
    )


# ── Orchestrator components ───────────────────────────────────────────────────

@pytest.fixture
def execution_manager():
    return ExecutionManager(orchestration_id=ORCH_ID)


@pytest.fixture
def retry_manager():
    return RetryManager(
        orchestration_id=ORCH_ID,
        policy=RetryPolicy(max_attempts=3, base_delay_seconds=0.0),
    )


@pytest.fixture
def no_retry_manager():
    return RetryManager(orchestration_id=ORCH_ID, policy=NO_RETRY_POLICY)


@pytest.fixture
def failure_handler():
    return FailureHandler()


@pytest.fixture
def workflow_planner():
    return WorkflowPlanner()


@pytest.fixture
def decision_engine(workflow_planner):
    return DecisionEngine(workflow_planner)


@pytest.fixture
def ctx_manager(workflow_context):
    return OrchestratorContextManager(
        context=workflow_context,
        orchestration_id=ORCH_ID,
    )


# ── Minimal concrete agent for testing ───────────────────────────────────────

def make_mock_agent_class(
    agent_type: AgentType = AgentType.GOAL_UNDERSTANDING,
    *,
    succeed: bool = True,
    raise_exc: Exception | None = None,
):
    """
    Return a concrete BaseAgent subclass whose execute() either succeeds,
    fails, or raises, depending on the parameters.

    Uses type() to build the class dynamically so that agent_type, succeed,
    and raise_exc are captured correctly — Python class bodies do not form
    closures over enclosing function locals.
    """
    from app.agents.base.base_agent import BaseAgent

    # Capture all closure variables as defaults on the execute method so
    # they are bound at class-creation time, not looked up at call time.
    async def _execute(
        self,
        context: AgentContext,
        _succeed: bool = succeed,
        _raise_exc: Exception | None = raise_exc,
        _agent_type: AgentType = agent_type,
    ) -> AgentResult:
        if _raise_exc is not None:
            raise _raise_exc
        if _succeed:
            return AgentResult.success_result(
                agent_name=_agent_type,
                message="Mock success",
                data={"mock": True},
            )
        return AgentResult.failure_result(
            agent_name=_agent_type,
            message="Mock failure",
            errors=["Mock failure"],
        )

    _MockAgent = type(
        "_MockAgent",
        (BaseAgent,),
        {
            "agent_type": agent_type,
            "description": "Test agent",
            "timeout": 5.0,
            "execute": _execute,
        },
    )
    return _MockAgent


@pytest.fixture
def mock_agent_class():
    return make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=True)


@pytest.fixture
def failing_agent_class():
    return make_mock_agent_class(AgentType.GOAL_UNDERSTANDING, succeed=False)


# ── Dispatcher ────────────────────────────────────────────────────────────────

@pytest.fixture
def dispatcher_with_mock_agent(fresh_registry, mock_agent_class, mock_db):
    fresh_registry.register_agent(AgentType.GOAL_UNDERSTANDING, mock_agent_class)
    return AgentDispatcher(agent_registry=fresh_registry, db=mock_db)


# ── Orchestrator ──────────────────────────────────────────────────────────────

@pytest.fixture
def orchestrator(fresh_registry):
    return Orchestrator(agent_registry=fresh_registry)


@pytest.fixture
def orchestration_request(workflow_context):
    return OrchestrationRequest(
        user_id=USER_ID,
        intent="plan_goal",
        workflow_context=workflow_context,
        timeout_seconds=30.0,
    )


# ── Factory patches ───────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def patch_ai_factory(mock_llm_service, mock_memory_manager):
    """
    Patch create_llm_service and create_memory_manager globally so no
    test ever tries to connect to Gemini or ChromaDB.
    """
    with (
        patch("app.ai.factory.create_llm_service", return_value=mock_llm_service),
        patch("app.ai.factory.create_memory_manager", return_value=mock_memory_manager),
        patch("app.orchestrator.orchestrator.create_llm_service", return_value=mock_llm_service),
        patch("app.orchestrator.orchestrator.create_memory_manager", return_value=mock_memory_manager),
        patch("app.orchestrator.orchestrator.register_default_tools", return_value=ToolRegistry.get_instance()),
    ):
        yield
