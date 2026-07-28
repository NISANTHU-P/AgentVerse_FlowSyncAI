"""
agents/base/__init__.py

Public API of the FlowSync AI agent framework.

Every agent module imports from here — never from individual files.
This keeps internal refactoring invisible to agent implementors.
"""

from app.agents.base.agent_types import AgentType, AgentStatus, AgentTier, AGENT_TIER_MAP
from app.agents.base.agent_context import AgentContext
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_memory import BaseAgentMemory, MemoryEntry, MemorySearchResult
from app.agents.base.agent_registry import AgentRegistry, registry
from app.agents.base.base_agent import BaseAgent
from app.agents.base.exceptions import (
    AgentException,
    AgentValidationException,
    AgentExecutionException,
    AgentTimeoutException,
    AgentMemoryException,
    AgentRegistryException,
)

__all__ = [
    # Types
    "AgentType",
    "AgentStatus",
    "AgentTier",
    "AGENT_TIER_MAP",
    # Core objects
    "AgentContext",
    "AgentResult",
    # Memory
    "BaseAgentMemory",
    "MemoryEntry",
    "MemorySearchResult",
    # Registry
    "AgentRegistry",
    "registry",
    # Base class
    "BaseAgent",
    # Exceptions
    "AgentException",
    "AgentValidationException",
    "AgentExecutionException",
    "AgentTimeoutException",
    "AgentMemoryException",
    "AgentRegistryException",
]
