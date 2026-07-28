"""
agent_registry.py

Thread-safe singleton registry for all FlowSync AI agents.

Design principles:
  - Single source of truth for agent discovery at runtime.
  - Agents register themselves by type — the Orchestrator never
    imports agent classes directly, only resolves them through the registry.
  - Singleton pattern via module-level instance — safe for async FastAPI
    because Python's GIL protects dict operations.
  - Supports lazy registration: agents can be registered at import time
    using the @registry.register decorator.

Usage:
    # Register (typically in each agent module's bottom)
    registry.register_agent(AgentType.GOAL_UNDERSTANDING, GoalUnderstandingAgent)

    # Resolve and instantiate
    agent_cls = registry.get(AgentType.GOAL_UNDERSTANDING)
    agent = agent_cls()

    # Decorator style
    @registry.register(AgentType.GOAL_UNDERSTANDING)
    class GoalUnderstandingAgent(BaseAgent): ...
"""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING

from app.agents.base.agent_types import AgentType, AgentTier, AGENT_TIER_MAP
from app.agents.base.exceptions import AgentRegistryException
from app.core.logging import get_logger

if TYPE_CHECKING:
    from app.agents.base.base_agent import BaseAgent

logger = get_logger(__name__)


class AgentRegistry:
    """
    Thread-safe registry that maps AgentType → BaseAgent subclass.

    All public methods are safe to call from multiple async tasks
    because dict reads/writes in CPython are GIL-protected and the
    internal lock guards multi-step operations.
    """

    def __init__(self) -> None:
        self._registry: dict[AgentType, type[BaseAgent]] = {}
        self._lock = threading.Lock()

    # ── Registration ──────────────────────────────────────────────────────────

    def register_agent(
        self,
        agent_type: AgentType,
        agent_class: type[BaseAgent],
        *,
        overwrite: bool = False,
    ) -> None:
        """
        Register an agent class under its AgentType key.

        overwrite=False (default) raises AgentRegistryException if the
        type is already registered, preventing accidental shadowing.
        """
        with self._lock:
            if agent_type in self._registry and not overwrite:
                raise AgentRegistryException(
                    f"Agent '{agent_type}' is already registered. "
                    f"Pass overwrite=True to replace it."
                )
            self._registry[agent_type] = agent_class
            logger.debug("Registered agent: %s → %s", agent_type, agent_class.__name__)

    def register(
        self,
        agent_type: AgentType,
        *,
        overwrite: bool = False,
    ):
        """
        Class decorator for inline registration.

        @registry.register(AgentType.GOAL_UNDERSTANDING)
        class GoalUnderstandingAgent(BaseAgent): ...
        """
        def decorator(cls: type[BaseAgent]) -> type[BaseAgent]:
            self.register_agent(agent_type, cls, overwrite=overwrite)
            return cls
        return decorator

    # ── Retrieval ─────────────────────────────────────────────────────────────

    def get(self, agent_type: AgentType) -> type[BaseAgent]:
        """
        Return the agent class for the given type.
        Raises AgentRegistryException if not registered.
        """
        agent_class = self._registry.get(agent_type)
        if agent_class is None:
            raise AgentRegistryException(
                f"Agent '{agent_type}' is not registered. "
                f"Registered agents: {self.list_registered()}"
            )
        return agent_class

    def get_or_none(self, agent_type: AgentType) -> type[BaseAgent] | None:
        """Return the agent class or None — never raises."""
        return self._registry.get(agent_type)

    # ── Removal ───────────────────────────────────────────────────────────────

    def remove(self, agent_type: AgentType) -> bool:
        """
        Unregister an agent. Returns True if removed, False if not found.
        Primarily used in tests to swap implementations.
        """
        with self._lock:
            if agent_type in self._registry:
                del self._registry[agent_type]
                logger.debug("Unregistered agent: %s", agent_type)
                return True
            return False

    # ── Introspection ─────────────────────────────────────────────────────────

    def is_registered(self, agent_type: AgentType) -> bool:
        return agent_type in self._registry

    def list_registered(self) -> list[AgentType]:
        """Return all currently registered agent types."""
        return list(self._registry.keys())

    def list_by_tier(self, tier: AgentTier) -> list[AgentType]:
        """Return all registered agents belonging to a specific tier."""
        return [
            agent_type
            for agent_type in self._registry
            if AGENT_TIER_MAP.get(agent_type) == tier
        ]

    def count(self) -> int:
        return len(self._registry)

    def summary(self) -> dict[str, str]:
        """Return a human-readable map of agent_type → class_name."""
        return {
            agent_type.value: cls.__name__
            for agent_type, cls in self._registry.items()
        }

    def __repr__(self) -> str:
        return f"AgentRegistry(registered={self.count()}/{len(AgentType)})"


# ── Module-level singleton ────────────────────────────────────────────────────
# Import this instance everywhere — never instantiate AgentRegistry directly.
registry = AgentRegistry()
