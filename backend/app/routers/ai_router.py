"""
routers/ai_router.py

AI orchestration endpoints.

Exposes the Orchestrator, AgentRegistry, and ToolRegistry to the API layer.
All routes require JWT authentication.

Endpoints:
    POST /ai/run                  — Run the orchestrator from a natural language request
    POST /ai/agent/{agent_type}   — Run a single registered agent directly
    GET  /ai/agents               — List all registered agents with metadata
    GET  /ai/health               — AI subsystem health check
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base.agent_context import AgentContext
import app.agents.base.agent_registry as _agent_reg_module
from app.agents.base.agent_types import AgentType, AgentStatus, AGENT_TIER_MAP
from app.database.session import get_db
from app.models.user import User
from app.core.logging import get_logger
import app.core.security.dependencies as _auth
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

# Module-level reference kept so tests can patch
# "app.routers.ai_router.agent_registry" directly.
agent_registry = _agent_reg_module.registry


def _get_agent_registry():
    """Return the current agent registry.

    Always reads from the source module attribute so that
    patch("app.agents.base.agent_registry.registry") takes effect.
    Also handles patch("app.routers.ai_router.agent_registry") by
    checking if the router-level name differs from the original.
    """
    import sys
    router_reg = sys.modules[__name__].__dict__.get("agent_registry")
    src_reg = _agent_reg_module.registry
    # If the router-level name was patched to something other than the
    # source module's current value, the router-level patch wins.
    # Otherwise use the source module attribute (which may itself be patched).
    if router_reg is not src_reg and router_reg is not _original_agent_registry:
        return router_reg
    return src_reg


# Capture the original registry object at import time so we can detect
# when the router-level name has been replaced by a test patch.
_original_agent_registry = _agent_reg_module.registry

_bearer = HTTPBearer(auto_error=False)


async def _get_current_active_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Late-binding auth dependency — delegates through the module attribute
    so unittest.mock.patch takes effect at request time."""
    return await _auth.get_current_active_user(credentials=credentials, db=db)

logger = get_logger(__name__)

router = APIRouter(prefix="/ai", tags=["AI"])


# ── Lazy Orchestrator singleton ───────────────────────────────────────────────

_orchestrator_lock = threading.Lock()


def _get_orchestrator():
    """
    Return the module-level Orchestrator singleton.
    Built once on first call; safe because AgentRegistry is already populated
    at startup via the lifespan import of app.agents.
    Thread-safe via double-checked locking.
    """
    from app.orchestrator.orchestrator import Orchestrator
    if _get_orchestrator._instance is None:
        with _orchestrator_lock:
            if _get_orchestrator._instance is None:
                _get_orchestrator._instance = Orchestrator(agent_registry=_get_agent_registry())
                logger.info("Orchestrator singleton created.")
    return _get_orchestrator._instance


_get_orchestrator._instance = None  # type: ignore[attr-defined]


# ── Request / Response schemas ────────────────────────────────────────────────

# Keys that agents/infrastructure set internally — callers must not supply them
_RESERVED_METADATA_KEYS = frozenset({"_tool_registry", "_user", "_db"})


def _sanitize_metadata(raw: dict[str, Any]) -> dict[str, Any]:
    """Strip reserved internal keys from caller-supplied metadata."""
    return {k: v for k, v in raw.items() if k not in _RESERVED_METADATA_KEYS}


class AIRunRequest(BaseModel):
    request: str = Field(..., min_length=1, max_length=4000, description="Natural language request / intent")
    project_id: str | None = Field(default=None)
    goal_id: str | None = Field(default=None)
    task_id: str | None = Field(default=None)
    conversation_id: str | None = Field(default=None)
    metadata: dict[str, Any] = Field(default_factory=dict, max_length=32)


class AgentRunRequest(BaseModel):
    project_id: str | None = Field(default=None)
    goal_id: str | None = Field(default=None)
    task_id: str | None = Field(default=None)
    metadata: dict[str, Any] = Field(default_factory=dict, max_length=32)


class AIRunResponse(BaseModel):
    orchestration_id: str
    workflow_id: str
    success: bool
    intent: str
    execution_status: str
    selected_agents: dict[str, int]   # counts: run / succeeded / failed / skipped
    outputs: dict[str, dict[str, Any]]
    warnings: list[str]
    errors: list[str]
    execution_time: float
    started_at: datetime
    finished_at: datetime | None


class AgentRunResponse(BaseModel):
    success: bool
    agent_name: str
    status: AgentStatus
    message: str
    data: dict[str, Any]
    warnings: list[str]
    errors: list[str]
    execution_time: float


class AgentInfo(BaseModel):
    agent_type: str
    class_name: str
    tier: str
    registered: bool


class AgentListResponse(BaseModel):
    total_defined: int
    total_registered: int
    agents: list[AgentInfo]


class AIHealthResponse(BaseModel):
    registry_status: str
    registered_agents: int
    total_agent_types: int
    registered_tools: int
    orchestrator_available: bool
    workflow_engine_available: bool


# ── POST /ai/run ──────────────────────────────────────────────────────────────

@router.post(
    "/run",
    response_model=AIRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Run the AI orchestrator",
    description=(
        "Submit a natural language request to the Orchestrator. "
        "The Orchestrator selects agents, builds an execution plan, "
        "dispatches agents, and returns merged outputs."
    ),
)
async def run_orchestrator(
    payload: AIRunRequest,
    current_user: User = Depends(_get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AIRunResponse:
    from app.orchestrator.orchestrator import OrchestrationRequest
    from app.workflow.workflow_context import WorkflowContext

    orchestrator = _get_orchestrator()

    # Build WorkflowContext — the shared envelope for this run
    intent = _resolve_intent(payload.request)

    # Merge request text into workflow metadata so agents can access it
    # For chat/general intents, use 'chat' output type so the agent responds conversationally
    output_type = "chat" if intent == "chat" else "summary"
    workflow_metadata = {
        "request": payload.request,
        "user_goal": payload.request,
        "output_type": output_type,
        "tone": "professional",
        **_sanitize_metadata(payload.metadata),
    }

    wf_context = WorkflowContext(
        user_id=current_user.id,
        project_id=payload.project_id,
        goal_id=payload.goal_id,
        task_id=payload.task_id,
        workflow_name="api_run",
        **({"conversation_id": payload.conversation_id} if payload.conversation_id else {}),
        metadata=workflow_metadata,
    )

    orch_request = OrchestrationRequest(
        user_id=current_user.id,
        intent=intent,
        workflow_context=wf_context,
        context_hints={
            "project_id": payload.project_id,
            "goal_id": payload.goal_id,
            "task_id": payload.task_id,
        },
        metadata=workflow_metadata,
    )

    result = await orchestrator.run(orch_request, db=db)

    execution_status = "success" if result.success else (
        "partial" if result.agents_succeeded > 0 else "failed"
    )

    return AIRunResponse(
        orchestration_id=result.orchestration_id,
        workflow_id=wf_context.workflow_id,
        success=result.success,
        intent=result.intent,
        execution_status=execution_status,
        selected_agents={
            "run": result.agents_run,
            "succeeded": result.agents_succeeded,
            "failed": result.agents_failed,
            "skipped": result.agents_skipped,
        },
        outputs=result.agent_outputs,
        warnings=result.warnings,
        errors=result.errors,
        execution_time=round(result.execution_time_seconds, 3),
        started_at=result.started_at,
        finished_at=result.finished_at,
    )


def _resolve_intent(request: str) -> str:
    """Map free-text user request to a known orchestrator intent."""
    text = request.lower().strip()
    # Greetings and short generic phrases → chat
    _greetings = {"hi", "hello", "hey", "howdy", "sup", "yo", "hiya", "greetings"}
    if text in _greetings or (len(text.split()) <= 3 and any(text.startswith(g) for g in _greetings)):
        return "chat"
    if any(k in text for k in ("plan", "goal", "objective", "target")):
        return "plan_goal"
    if any(k in text for k in ("schedule", "calendar", "time slot", "book")):
        return "schedule"
    if any(k in text for k in ("focus", "distract", "concentrate")):
        return "focus"
    if any(k in text for k in ("review", "progress", "status", "report")):
        return "review"
    if any(k in text for k in ("research", "find", "search", "look up")):
        return "research"
    if any(k in text for k in ("notify", "remind", "alert")):
        return "notify"
    if any(k in text for k in ("analyse", "analyze", "analytics", "insight", "habit")):
        return "analyse"
    if any(k in text for k in ("team", "collaborate", "message", "email", "slack")):
        return "collaborate"
    return "chat"


# ── POST /ai/agent/{agent_type} ───────────────────────────────────────────────

@router.post(
    "/agent/{agent_type}",
    response_model=AgentRunResponse,
    status_code=status.HTTP_200_OK,
    summary="Run a single agent directly",
    description=(
        "Instantiate and execute a single registered agent by its type. "
        "Bypasses the full orchestration pipeline."
    ),
)
async def run_single_agent(
    agent_type: str,
    payload: AgentRunRequest,
    current_user: User = Depends(_get_current_active_user),
    db: AsyncSession = Depends(get_db),
) -> AgentRunResponse:
    # Validate AgentType
    try:
        resolved_type = AgentType(agent_type)
    except ValueError:
        valid = [t.value for t in AgentType]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Unknown agent_type '{agent_type}'. Valid values: {valid}",
        )

    # Resolve agent class from registry
    agent_class = _get_agent_registry().get_or_none(resolved_type)
    if agent_class is None:
        logger.warning("Agent requested but not registered: %s", agent_type)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Agent '{agent_type}' is not available.",
        )

    # Validate scope hierarchy before constructing AgentContext
    goal_id = payload.goal_id
    task_id = payload.task_id
    project_id = payload.project_id

    if task_id and not goal_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="task_id requires goal_id to be set.",
        )
    if goal_id and not project_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="goal_id requires project_id to be set.",
        )

    from app.ai.factory import register_default_tools
    tool_registry = register_default_tools(db)

    context = AgentContext(
        user_id=current_user.id,
        project_id=project_id,
        goal_id=goal_id,
        task_id=task_id,
        metadata={"_tool_registry": tool_registry, **_sanitize_metadata(payload.metadata)},
    )

    # Instantiate and run
    try:
        agent = agent_class(db=db, memory=None)
    except Exception as exc:
        logger.error("Agent instantiation failed | type=%s | %s", agent_type, exc, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Agent '{agent_type}' could not be initialised.",
        )

    result = await agent.run(context)

    return AgentRunResponse(
        success=result.success,
        agent_name=result.agent_name,
        status=result.status,
        message=result.message,
        data=result.data,
        warnings=result.warnings,
        errors=result.errors,
        execution_time=round(result.execution_time, 3),
    )


# ── GET /ai/agents ────────────────────────────────────────────────────────────

@router.get(
    "/agents",
    response_model=AgentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all registered agents",
    description="Returns every AgentType with its implementing class, tier, and registration status.",
)
async def list_agents(
    current_user: User = Depends(_get_current_active_user),
) -> AgentListResponse:
    agents: list[AgentInfo] = []

    for agent_type in AgentType:
        agent_class = _get_agent_registry().get_or_none(agent_type)
        tier = AGENT_TIER_MAP.get(agent_type)
        agents.append(AgentInfo(
            agent_type=agent_type.value,
            class_name=agent_class.__name__ if agent_class else "unregistered",
            tier=tier.value if tier else "unknown",
            registered=agent_class is not None,
        ))

    registered_count = sum(1 for a in agents if a.registered)

    return AgentListResponse(
        total_defined=len(AgentType),
        total_registered=registered_count,
        agents=agents,
    )


# ── GET /ai/health ────────────────────────────────────────────────────────────

@router.get(
    "/health",
    response_model=AIHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="AI subsystem health check",
    description="Returns registry status, agent count, tool count, and component availability.",
)
async def ai_health(
    current_user: User = Depends(_get_current_active_user),
) -> AIHealthResponse:
    from app.ai.tools.tool_registry import ToolRegistry

    tool_registry = ToolRegistry.get_instance()
    registered_agents = _get_agent_registry().count()
    registered_tools = tool_registry.count

    orchestrator = _get_orchestrator()
    workflow_engine_available = orchestrator._workflow_engine is not None

    registry_status = "healthy" if registered_agents > 0 else "empty"

    return AIHealthResponse(
        registry_status=registry_status,
        registered_agents=registered_agents,
        total_agent_types=len(AgentType),
        registered_tools=registered_tools,
        orchestrator_available=True,
        workflow_engine_available=workflow_engine_available,
    )
