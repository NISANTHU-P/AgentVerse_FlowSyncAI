"""
factory.py

AI Infrastructure Factory.

Provides factory functions that build fully wired AI infrastructure objects
ready for injection into agents and the Orchestrator.

This is the single place where all AI components are assembled.
Agents never instantiate LLMService, MemoryManager, or ToolRegistry directly.

Usage (in agent or Orchestrator):
    from app.ai.factory import create_llm_service, create_memory_manager, get_tool_registry

    llm = create_llm_service()
    memory = create_memory_manager(session_id="req-abc", agent_name="goal_understanding")
    registry = get_tool_registry()
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.config.ai_settings import get_ai_settings
from app.ai.llm.groq_client import GroqClient as GeminiClient
from app.ai.llm.llm_service import LLMService
from app.ai.llm.prompt_manager import PromptManager
from app.ai.llm.prompt_loader import PromptLoader
from app.ai.llm.token_counter import TokenCounter
from app.ai.memory.memory_manager import MemoryManager
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.ai.tools.tool_registry import ToolRegistry
from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Shared stateless singletons (safe to reuse across requests) ───────────────
_shared_prompt_loader: PromptLoader | None = None
_shared_prompt_manager: PromptManager | None = None


def _get_shared_prompt_manager() -> PromptManager:
    """Return a process-wide PromptManager singleton (stateless after init)."""
    global _shared_prompt_loader, _shared_prompt_manager
    if _shared_prompt_manager is None:
        settings = get_ai_settings()
        _shared_prompt_loader = PromptLoader(settings)
        _shared_prompt_manager = PromptManager(_shared_prompt_loader, settings)
    return _shared_prompt_manager


def create_llm_service(
    temperature: float | None = None,
) -> LLMService:
    """
    Build a fully wired LLMService instance.

    Uses the singleton GeminiClient and shared PromptManager.
    TokenCounter is fresh per call — it accumulates per-session stats.
    """
    settings = get_ai_settings()
    client = GeminiClient.get_instance(settings)
    prompt_manager = _get_shared_prompt_manager()
    token_counter = TokenCounter(settings)

    service = LLMService(
        client=client,
        prompt_manager=prompt_manager,
        token_counter=token_counter,
        settings=settings,
    )
    logger.debug("LLMService created | model=%s", settings.gemini_model)
    return service


def create_memory_manager(
    session_id: str,
    agent_name: str,
    vector_store: BaseVectorStore | None = None,
) -> MemoryManager:
    """
    Build a MemoryManager for a single agent session.

    Args:
        session_id:   Unique ID for this request/session (used for logging and vector metadata)
        agent_name:   Agent name for working memory namespacing
        vector_store: Optional vector store backend (defaults to NullVectorStore)
    """
    settings = get_ai_settings()
    store = vector_store or NullVectorStore()
    manager = MemoryManager(
        session_id=session_id,
        agent_name=agent_name,
        vector_store=store,
        settings=settings,
    )
    logger.debug("MemoryManager created | session=%s | agent=%s", session_id, agent_name)
    return manager


def get_tool_registry() -> ToolRegistry:
    """
    Return the singleton ToolRegistry.

    On first call, registers all built-in tools.
    Subsequent calls return the already-populated registry.
    """
    return ToolRegistry.get_instance()


def register_default_tools(db: AsyncSession, vector_store: BaseVectorStore | None = None) -> ToolRegistry:
    """
    Register all built-in tools into the registry with the given DB session.

    Called once per request by the Orchestrator or WorkflowEngine.
    Re-registers tools on every call so each tool holds the current
    request-scoped AsyncSession — prevents stale session errors across requests.

    Args:
        db:           Request-scoped AsyncSession
        vector_store: Optional vector store for documentation tools
    """
    from app.ai.tools.task_tool import (
        GetTasksTool, GetTaskByIdTool, UpdateTaskStatusTool, GetTaskDependenciesTool,
    )
    from app.ai.tools.project_tool import (
        GetProjectsTool, GetProjectByIdTool, GetGoalsTool, GetGoalByIdTool,
    )
    from app.ai.tools.calendar_tool import (
        GetCalendarEventsTool, GetSchedulesTool, CheckAvailabilityTool,
    )
    from app.ai.tools.notification_tool import (
        SendNotificationTool, GetNotificationsTool, MarkNotificationReadTool,
    )
    from app.ai.tools.analytics_tool import (
        GetWorkSessionsTool, GetProgressLogsTool, GetProductivitySummaryTool,
    )
    from app.ai.tools.documentation_tool import (
        StoreDocumentTool, SearchDocumentsTool, RetrieveDocumentTool, DeleteDocumentTool,
    )

    store = vector_store or NullVectorStore()
    registry = ToolRegistry.get_instance()

    # Always re-register with the current request-scoped db session.
    # ToolRegistry.register() overwrites existing entries, so each request
    # gets fresh tool instances bound to its own AsyncSession.
    registry.register_many([
        # Task tools
        GetTasksTool(db), GetTaskByIdTool(db),
        UpdateTaskStatusTool(db), GetTaskDependenciesTool(db),
        # Project tools
        GetProjectsTool(db), GetProjectByIdTool(db),
        GetGoalsTool(db), GetGoalByIdTool(db),
        # Calendar tools
        GetCalendarEventsTool(db), GetSchedulesTool(db), CheckAvailabilityTool(db),
        # Notification tools
        SendNotificationTool(db), GetNotificationsTool(db), MarkNotificationReadTool(db),
        # Analytics tools
        GetWorkSessionsTool(db), GetProgressLogsTool(db), GetProductivitySummaryTool(db),
        # Documentation tools
        StoreDocumentTool(store), SearchDocumentsTool(store),
        RetrieveDocumentTool(store), DeleteDocumentTool(store),
    ])

    logger.debug(
        "Tool registry refreshed | total=%d | categories=%s",
        registry.count,
        registry.categories(),
    )
    return registry
