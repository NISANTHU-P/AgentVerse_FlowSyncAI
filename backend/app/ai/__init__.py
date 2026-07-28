"""
app/ai/__init__.py

AI Infrastructure Layer for FlowSync AI.

Exposes the primary entry points used by agents and the Orchestrator:
  - LLMService      — all LLM interactions
  - MemoryManager   — unified memory facade
  - ToolRegistry    — tool discovery and execution
  - get_ai_settings — AI configuration singleton
  - Factory helpers — create_llm_service, create_memory_manager,
                      get_tool_registry, register_default_tools
"""

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.ai.llm.llm_service import LLMService, LLMResponse
from app.ai.llm.gemini_client import GeminiClient
from app.ai.llm.prompt_manager import PromptManager, RenderedPrompt
from app.ai.llm.token_counter import TokenCounter
from app.ai.memory.memory_manager import MemoryManager
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.ai.tools.tool_registry import ToolRegistry
from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult
from app.ai.factory import (
    create_llm_service,
    create_memory_manager,
    get_tool_registry,
    register_default_tools,
)

__all__ = [
    # Config
    "AISettings", "get_ai_settings",
    # LLM
    "LLMService", "LLMResponse",
    "GeminiClient",
    "PromptManager", "RenderedPrompt",
    "TokenCounter",
    # Memory
    "MemoryManager",
    "BaseVectorStore", "NullVectorStore",
    # Tools
    "ToolRegistry",
    "BaseTool", "ToolInput", "ToolResult",
    # Factory
    "create_llm_service",
    "create_memory_manager",
    "get_tool_registry",
    "register_default_tools",
]
