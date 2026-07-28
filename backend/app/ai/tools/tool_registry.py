"""
tool_registry.py

Thread-safe singleton registry for all FlowSync AI tools.

Responsibilities:
  - Register tool classes and instances
  - Discover tools by name, category, or permission
  - Execute tools by name (used by agents and the Orchestrator)
  - Provide metadata for all registered tools

Usage:
    registry = ToolRegistry.get_instance()

    # Register (typically done at startup)
    registry.register(TaskTool())

    # Execute from agent
    result = await registry.execute("task.get_tasks", input_data)

    # Discover
    tools = registry.list_by_category("task")
"""

from __future__ import annotations

import threading

from app.ai.tools.base_tool import BaseTool, ToolInput, ToolResult, ToolMetadata, ToolNotFoundError
from app.core.logging import get_logger

logger = get_logger(__name__)


class ToolRegistry:
    """
    Thread-safe singleton registry for all tools.

    Tools are registered by their `name` class attribute.
    Duplicate registrations overwrite the previous entry with a warning.
    """

    _instance: ToolRegistry | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self) -> None:
        self._tools: dict[str, BaseTool] = {}

    # ── Singleton ─────────────────────────────────────────────────────────────

    @classmethod
    def get_instance(cls) -> ToolRegistry:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
                    logger.info("ToolRegistry initialized.")
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset singleton — for testing only."""
        with cls._lock:
            cls._instance = None

    # ── Registration ──────────────────────────────────────────────────────────

    def register(self, tool: BaseTool) -> None:
        """Register a tool instance. Overwrites existing registration on refresh."""
        # Single lock acquisition — consistent with register_many.
        # Logging outside the lock to avoid holding it during I/O.
        with self._lock:
            self._tools[tool.name] = tool
        logger.debug("Tool registered: %s (category=%s)", tool.name, tool.category)

    def register_many(self, tools: list[BaseTool]) -> None:
        """Register multiple tools atomically."""
        with self._lock:
            for tool in tools:
                self._tools[tool.name] = tool
        for tool in tools:
            logger.debug("Tool registered: %s (category=%s)", tool.name, tool.category)

    def unregister(self, name: str) -> bool:
        """Remove a tool by name. Returns True if it existed."""
        if name in self._tools:
            del self._tools[name]
            logger.info("Tool unregistered: %s", name)
            return True
        return False

    # ── Execution ─────────────────────────────────────────────────────────────

    async def execute(self, tool_name: str, input_data: ToolInput) -> ToolResult:
        """
        Execute a registered tool by name.

        Raises:
            ToolNotFoundError: If no tool with the given name is registered.
        """
        tool = self.get(tool_name)
        logger.info(
            "ToolRegistry executing | tool=%s | user=%s",
            tool_name, input_data.user_id,
        )
        return await tool.run(input_data)

    # ── Discovery ─────────────────────────────────────────────────────────────

    def get(self, name: str) -> BaseTool:
        """Return a tool by name or raise ToolNotFoundError."""
        tool = self._tools.get(name)
        if tool is None:
            logger.debug("Tool not found: %r | available: %s", name, list(self._tools.keys()))
            raise ToolNotFoundError(f"Tool '{name}' is not registered.")
        return tool

    def has(self, name: str) -> bool:
        return name in self._tools

    def list_all(self) -> list[BaseTool]:
        return list(self._tools.values())

    def list_by_category(self, category: str) -> list[BaseTool]:
        return [t for t in self._tools.values() if t.category == category]

    def list_by_permission(self, permission: str) -> list[BaseTool]:
        return [
            t for t in self._tools.values()
            if permission in t.required_permissions
        ]

    def list_read_only(self) -> list[BaseTool]:
        return [t for t in self._tools.values() if t.is_read_only]

    def get_all_metadata(self) -> list[ToolMetadata]:
        return [t.get_metadata() for t in self._tools.values()]

    def get_metadata(self, name: str) -> ToolMetadata:
        return self.get(name).get_metadata()

    # ── Stats ─────────────────────────────────────────────────────────────────

    @property
    def count(self) -> int:
        return len(self._tools)

    def categories(self) -> list[str]:
        return sorted({t.category for t in self._tools.values()})

    def __repr__(self) -> str:
        return f"<ToolRegistry tools={self.count} categories={self.categories()}>"
