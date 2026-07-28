"""
workflow_registry.py

Thread-safe registry for all FlowSync workflow definitions.

Responsibilities:
  - Register workflow definitions (name → WorkflowDefinition).
  - Resolve workflow definitions by name and optional version.
  - Compile and cache LangGraph graphs on first access.
  - Support versioned workflows (name + version → definition).
  - Provide discovery: list all registered workflows.

Design:
  - Singleton pattern — one registry per process.
  - WorkflowDefinition is the registration unit: it carries the
    workflow name, version, description, and a factory function that
    builds the WorkflowGraphBuilder.
  - Graphs are compiled lazily on first get() call and cached.
  - The @registry.register decorator is the primary registration API.

Usage:
    from app.workflow.workflow_registry import registry

    @registry.register("goal_planning", version="1.0.0")
    def build_goal_planning_graph() -> WorkflowGraphBuilder:
        builder = WorkflowGraphBuilder("goal_planning")
        builder.add_node("goal_understanding", goal_node)
        ...
        return builder

    # Resolve at runtime
    definition = registry.get("goal_planning")
    compiled_graph = definition.compiled_graph
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Callable

from langgraph.graph.state import CompiledStateGraph as CompiledGraph

from app.workflow.graph.graph_builder import WorkflowGraphBuilder
from app.workflow.workflow_exceptions import (
    WorkflowNotFoundError,
    WorkflowAlreadyRegisteredError,
)
from app.core.logging import get_logger

logger = get_logger(__name__)

# Factory function type: () → WorkflowGraphBuilder
GraphFactory = Callable[[], WorkflowGraphBuilder]


# ── Workflow Definition ───────────────────────────────────────────────────────

@dataclass
class WorkflowDefinition:
    """
    Registration record for a single workflow.

    Holds the factory function that builds the graph builder.
    The compiled graph is cached on first access.
    """
    name: str
    version: str
    description: str
    factory: GraphFactory
    tags: list[str] = field(default_factory=list)

    # Lazily compiled — None until first get_compiled_graph() call
    _compiled: CompiledGraph | None = field(default=None, init=False, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)

    def get_compiled_graph(self) -> CompiledGraph:
        """
        Return the compiled LangGraph graph, building it on first call.
        Thread-safe via double-checked locking.
        """
        if self._compiled is None:
            with self._lock:
                if self._compiled is None:
                    builder = self.factory()
                    self._compiled = builder.compile()
                    logger.info(
                        "Workflow graph compiled | name=%s | version=%s",
                        self.name, self.version,
                    )
        return self._compiled

    def invalidate(self) -> None:
        """Force recompilation on next access (e.g., after hot-reload)."""
        with self._lock:
            self._compiled = None

    @property
    def registry_key(self) -> str:
        return f"{self.name}:{self.version}"


# ── Workflow Registry ─────────────────────────────────────────────────────────

class WorkflowRegistry:
    """
    Thread-safe singleton registry for all workflow definitions.

    Registration key: "{name}:{version}"
    Default version: "1.0.0"

    The registry never executes workflows — it only stores definitions
    and provides compiled graphs to the WorkflowEngine.
    """

    _instance: WorkflowRegistry | None = None
    _singleton_lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._definitions: dict[str, WorkflowDefinition] = {}
        self._lock = threading.Lock()

    # ── Singleton ─────────────────────────────────────────────────────────────

    @classmethod
    def get_instance(cls) -> WorkflowRegistry:
        if cls._instance is None:
            with cls._singleton_lock:
                if cls._instance is None:
                    cls._instance = cls()
                    logger.info("WorkflowRegistry initialized.")
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset singleton — for testing only."""
        with cls._singleton_lock:
            cls._instance = None

    # ── Registration ──────────────────────────────────────────────────────────

    def register_definition(
        self,
        definition: WorkflowDefinition,
        *,
        overwrite: bool = False,
    ) -> None:
        """
        Register a WorkflowDefinition.

        Raises WorkflowAlreadyRegisteredError if the key exists and
        overwrite=False (default).
        """
        with self._lock:
            key = definition.registry_key
            if key in self._definitions and not overwrite:
                raise WorkflowAlreadyRegisteredError(key)
            self._definitions[key] = definition
            logger.info(
                "Workflow registered | name=%s | version=%s | tags=%s",
                definition.name, definition.version, definition.tags,
            )

    def register(
        self,
        name: str,
        *,
        version: str = "1.0.0",
        description: str = "",
        tags: list[str] | None = None,
        overwrite: bool = False,
    ) -> Callable[[GraphFactory], GraphFactory]:
        """
        Decorator for registering a workflow graph factory function.

        Usage:
            @registry.register("goal_planning", description="Full goal planning pipeline")
            def build_goal_planning() -> WorkflowGraphBuilder:
                ...
        """
        def decorator(factory: GraphFactory) -> GraphFactory:
            definition = WorkflowDefinition(
                name=name,
                version=version,
                description=description or f"Workflow: {name}",
                factory=factory,
                tags=tags or [],
            )
            self.register_definition(definition, overwrite=overwrite)
            return factory
        return decorator

    # ── Retrieval ─────────────────────────────────────────────────────────────

    def get(
        self,
        name: str,
        version: str = "1.0.0",
    ) -> WorkflowDefinition:
        """
        Return the WorkflowDefinition for the given name and version.
        Raises WorkflowNotFoundError if not registered.
        """
        key = f"{name}:{version}"
        definition = self._definitions.get(key)
        if definition is None:
            raise WorkflowNotFoundError(key)
        return definition

    def get_compiled_graph(
        self,
        name: str,
        version: str = "1.0.0",
    ) -> CompiledGraph:
        """Convenience: resolve definition and return its compiled graph."""
        return self.get(name, version).get_compiled_graph()

    def has(self, name: str, version: str = "1.0.0") -> bool:
        return f"{name}:{version}" in self._definitions

    # ── Discovery ─────────────────────────────────────────────────────────────

    def list_all(self) -> list[WorkflowDefinition]:
        """Return all registered workflow definitions."""
        return list(self._definitions.values())

    def list_names(self) -> list[str]:
        """Return unique workflow names (without version)."""
        return sorted({d.name for d in self._definitions.values()})

    def list_versions(self, name: str) -> list[str]:
        """Return all registered versions for a workflow name."""
        return [
            d.version
            for d in self._definitions.values()
            if d.name == name
        ]

    def list_by_tag(self, tag: str) -> list[WorkflowDefinition]:
        return [d for d in self._definitions.values() if tag in d.tags]

    def count(self) -> int:
        return len(self._definitions)

    def summary(self) -> list[dict]:
        return [
            {
                "name": d.name,
                "version": d.version,
                "description": d.description,
                "tags": d.tags,
            }
            for d in self._definitions.values()
        ]

    def __repr__(self) -> str:
        return f"<WorkflowRegistry registered={self.count()}>"


# ── Module-level singleton ────────────────────────────────────────────────────
registry = WorkflowRegistry.get_instance()
