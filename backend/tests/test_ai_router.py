"""
tests/test_ai_router.py

Integration tests for the AI router endpoints.
Covers:
  POST /ai/run          — success, missing fields, orchestrator failure
  POST /ai/agent/{type} — success, invalid type, unregistered agent,
                          scope hierarchy violations, agent failure
  GET  /ai/agents       — lists all agent types
  GET  /ai/health       — returns health info

All auth, DB, orchestrator, and agent execution are mocked.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from httpx import AsyncClient, ASGITransport

from app.main import app
from app.orchestrator.orchestrator import OrchestrationResult
from app.agents.base.agent_types import AgentType, AgentStatus
from app.agents.base.agent_result import AgentResult
from tests.conftest import USER_ID, PROJECT_ID, GOAL_ID, TASK_ID

BASE = "/api/v1"


# ── Auth mock ─────────────────────────────────────────────────────────────────

def _mock_user():
    user = MagicMock()
    user.id = USER_ID
    user.email = "test@example.com"
    user.is_active = True
    return user


def _mock_result(success: bool = True) -> OrchestrationResult:
    from datetime import datetime, timezone
    return OrchestrationResult(
        orchestration_id="orch-test-001",
        success=success,
        intent="plan_goal",
        user_id=USER_ID,
        agents_run=1,
        agents_succeeded=1 if success else 0,
        agents_failed=0 if success else 1,
        agents_skipped=0,
        agent_outputs={"goal_understanding": {"tasks": []}},
        errors=[] if success else ["Agent failed"],
        warnings=[],
        execution_time_seconds=0.5,
        started_at=datetime.now(tz=timezone.utc),
        finished_at=datetime.now(tz=timezone.utc),
    )


def _mock_agent_result(success: bool = True) -> AgentResult:
    if success:
        return AgentResult.success_result(
            agent_name=AgentType.GOAL_UNDERSTANDING,
            message="Done",
            data={"result": "ok"},
        )
    return AgentResult.failure_result(
        agent_name=AgentType.GOAL_UNDERSTANDING,
        message="Failed",
        errors=["Failed"],
    )


# ── POST /ai/run ──────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_orchestrator_success():
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.routers.ai_router._get_orchestrator") as mock_get_orch,
    ):
        mock_orch = MagicMock()
        mock_orch.run = AsyncMock(return_value=_mock_result(success=True))
        mock_get_orch.return_value = mock_orch

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/run",
                json={
                    "request": "Plan my goal",
                    "project_id": PROJECT_ID,
                    "goal_id": GOAL_ID,
                },
                headers={"Authorization": "Bearer mock.token"},
            )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["orchestration_id"] == "orch-test-001"
    assert "selected_agents" in data
    assert "outputs" in data


@pytest.mark.asyncio
async def test_run_orchestrator_missing_request_field():
    """POST /ai/run with empty request string → 422."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/run",
                json={"request": ""},
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_run_orchestrator_no_auth():
    """POST /ai/run without auth → 401 or 403."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/ai/run", json={"request": "Plan my goal"})
    assert response.status_code in (401, 403)


@pytest.mark.asyncio
async def test_run_orchestrator_partial_success():
    """Orchestrator returns success=False → execution_status='failed'."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.routers.ai_router._get_orchestrator") as mock_get_orch,
    ):
        mock_orch = MagicMock()
        mock_orch.run = AsyncMock(return_value=_mock_result(success=False))
        mock_get_orch.return_value = mock_orch

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/run",
                json={"request": "Plan my goal"},
                headers={"Authorization": "Bearer mock.token"},
            )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is False
    assert data["execution_status"] == "failed"


# ── POST /ai/agent/{agent_type} ───────────────────────────────────────────────

@pytest.mark.asyncio
async def test_run_single_agent_success():
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.agents.base.agent_registry.registry") as mock_reg,
        patch("app.ai.factory.register_default_tools", return_value=MagicMock()),
    ):
        mock_agent_instance = MagicMock()
        mock_agent_instance.run = AsyncMock(return_value=_mock_agent_result(success=True))
        mock_agent_class = MagicMock(return_value=mock_agent_instance)
        mock_reg.get_or_none.return_value = mock_agent_class

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/agent/goal_understanding",
                json={"project_id": PROJECT_ID, "goal_id": GOAL_ID},
                headers={"Authorization": "Bearer mock.token"},
            )

    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True


@pytest.mark.asyncio
async def test_run_single_agent_invalid_type():
    """POST /ai/agent/nonexistent_type → 422."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/agent/nonexistent_agent_type_xyz",
                json={},
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_run_single_agent_unregistered():
    """Valid AgentType but not registered → 404."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.routers.ai_router.agent_registry") as mock_reg,
    ):
        mock_reg.get_or_none.return_value = None

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/agent/goal_understanding",
                json={},
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_run_single_agent_task_without_goal():
    """task_id without goal_id → 422."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.routers.ai_router.agent_registry") as mock_reg,
    ):
        mock_reg.get_or_none.return_value = MagicMock()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/agent/goal_understanding",
                json={"task_id": TASK_ID},  # no goal_id
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_run_single_agent_goal_without_project():
    """goal_id without project_id → 422."""
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.database.session.get_db", return_value=AsyncMock()),
        patch("app.routers.ai_router.agent_registry") as mock_reg,
    ):
        mock_reg.get_or_none.return_value = MagicMock()

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"{BASE}/ai/agent/goal_understanding",
                json={"goal_id": GOAL_ID},  # no project_id
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_run_single_agent_no_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(f"{BASE}/ai/agent/goal_understanding", json={})
    assert response.status_code in (401, 403)


# ── GET /ai/agents ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_agents_success():
    with patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                f"{BASE}/ai/agents",
                headers={"Authorization": "Bearer mock.token"},
            )
    assert response.status_code == 200
    data = response.json()
    assert "total_defined" in data
    assert "total_registered" in data
    assert "agents" in data
    assert data["total_defined"] == len(AgentType)
    # Every agent entry has required fields
    for agent in data["agents"]:
        assert "agent_type" in agent
        assert "class_name" in agent
        assert "tier" in agent
        assert "registered" in agent


@pytest.mark.asyncio
async def test_list_agents_no_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"{BASE}/ai/agents")
    assert response.status_code in (401, 403)


# ── GET /ai/health ────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ai_health_success():
    with (
        patch("app.core.security.dependencies.get_current_active_user", return_value=_mock_user()),
        patch("app.routers.ai_router._get_orchestrator") as mock_get_orch,
    ):
        mock_orch = MagicMock()
        mock_orch._workflow_engine = None
        mock_get_orch.return_value = mock_orch

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(
                f"{BASE}/ai/health",
                headers={"Authorization": "Bearer mock.token"},
            )

    assert response.status_code == 200
    data = response.json()
    assert "registry_status" in data
    assert "registered_agents" in data
    assert "registered_tools" in data
    assert "orchestrator_available" in data
    assert data["orchestrator_available"] is True


@pytest.mark.asyncio
async def test_ai_health_no_auth():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"{BASE}/ai/health")
    assert response.status_code in (401, 403)
