"""
base_tool.py

Abstract base class for all FlowSync AI tools.

Every tool in the system inherits BaseTool and implements execute().
The framework provides:
  - Structured input/output via Pydantic models
  - Permission checking before execution
  - Execution logging with timing
  - Error wrapping into ToolResult
  - Metadata for tool discovery

Tools are stateless — they receive all context via ToolInput and
return all results via ToolResult. They may call services/repositories
but must not hold state between calls.
"""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from pydantic import BaseModel, Field

from app.core.logging import get_logger

logger = get_logger(__name__)


# ── Input / Output Models ─────────────────────────────────────────────────────

class ToolInput(BaseModel):
    """Base input model for all tools. Subclasses add domain-specific fields."""
    user_id: str = Field(..., description="ID of the user invoking the tool")
    request_id: str | None = Field(default=None, description="Trace ID for logging")

    model_config = {"extra": "forbid"}


class ToolResult(BaseModel):
    """Standardized output envelope for all tool executions."""
    success: bool
    data: Any = None
    error: str | None = None
    tool_name: str = ""
    execution_time_ms: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)

    @classmethod
    def ok(cls, data: Any, tool_name: str = "", execution_time_ms: float = 0.0, metadata: dict | None = None) -> ToolResult:
        return cls(
            success=True,
            data=data,
            tool_name=tool_name,
            execution_time_ms=execution_time_ms,
            metadata=metadata or {},
        )

    @classmethod
    def fail(cls, error: str, tool_name: str = "", execution_time_ms: float = 0.0) -> ToolResult:
        return cls(
            success=False,
            error=error,
            tool_name=tool_name,
            execution_time_ms=execution_time_ms,
        )

    model_config = {"frozen": False}


# ── Tool Metadata ─────────────────────────────────────────────────────────────

class ToolMetadata(BaseModel):
    """Describes a tool for discovery and documentation."""
    name: str
    description: str
    category: str
    input_schema: dict = Field(default_factory=dict)
    required_permissions: list[str] = Field(default_factory=list)
    is_read_only: bool = True
    version: str = "1.0.0"

    model_config = {"frozen": True}


# ── Base Tool ─────────────────────────────────────────────────────────────────

class BaseTool(ABC):
    """
    Abstract base class for all FlowSync AI tools.

    Subclasses must define:
      - name        (class attribute)
      - description (class attribute)
      - category    (class attribute)
      - execute()   (async method)

    Subclasses may override:
      - required_permissions  (class attribute, default: [])
      - is_read_only          (class attribute, default: True)
      - check_permissions()   (for custom permission logic)
    """

    name: ClassVar[str]
    description: ClassVar[str]
    category: ClassVar[str]
    required_permissions: ClassVar[list[str]] = []
    is_read_only: ClassVar[bool] = True
    version: ClassVar[str] = "1.0.0"

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # Enforce that concrete (non-abstract) subclasses declare required attributes
        if not getattr(cls, "__abstractmethods__", None):
            for attr in ("name", "description", "category"):
                if not hasattr(cls, attr):
                    raise TypeError(
                        f"{cls.__name__} must define class attribute '{attr}'."
                    )

    # ── Public Entry Point ────────────────────────────────────────────────────

    async def run(self, input_data: ToolInput) -> ToolResult:
        """
        Execute the tool with full lifecycle management.

        Handles:
          - Permission checking
          - Timing
          - Exception wrapping
          - Logging
        """
        start = time.perf_counter()
        logger.info(
            "Tool start | name=%s | user=%s | request=%s",
            self.name, input_data.user_id, input_data.request_id,
        )

        try:
            await self.check_permissions(input_data)
            result = await self.execute(input_data)
            elapsed_ms = (time.perf_counter() - start) * 1000
            result.tool_name = self.name
            result.execution_time_ms = elapsed_ms

            logger.info(
                "Tool complete | name=%s | success=%s | time=%.1fms",
                self.name, result.success, elapsed_ms,
            )
            return result

        except ToolPermissionError as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.warning("Tool permission denied | name=%s | %s", self.name, exc)
            return ToolResult.fail(str(exc), tool_name=self.name, execution_time_ms=elapsed_ms)

        except Exception as exc:
            elapsed_ms = (time.perf_counter() - start) * 1000
            logger.error(
                "Tool error | name=%s | %s",
                self.name, exc, exc_info=True,
            )
            return ToolResult.fail(
                f"Tool '{self.name}' encountered an internal error.",
                tool_name=self.name,
                execution_time_ms=elapsed_ms,
            )

    # ── Abstract Methods ──────────────────────────────────────────────────────

    @abstractmethod
    async def execute(self, input_data: ToolInput) -> ToolResult:
        """
        Core tool logic. Implement in every subclass.

        Must return a ToolResult — never raise (use ToolResult.fail() for errors).
        """
        ...

    # ── Overridable Hooks ─────────────────────────────────────────────────────

    async def check_permissions(self, input_data: ToolInput) -> None:
        """
        Verify the caller has required permissions.
        Raise ToolPermissionError if access should be denied.

        Default implementation enforces that input_data.user_id is non-empty,
        preventing anonymous tool invocations. Subclasses may override for
        finer-grained checks (e.g., role-based access).
        """
        if not input_data.user_id:
            raise ToolPermissionError(
                f"Tool '{self.name}' requires an authenticated user_id."
            )

    # ── Metadata ──────────────────────────────────────────────────────────────

    @classmethod
    def get_metadata(cls) -> ToolMetadata:
        """Return structured metadata for tool discovery."""
        input_schema: dict = {}
        return ToolMetadata(
            name=cls.name,
            description=cls.description,
            category=cls.category,
            input_schema=input_schema,
            required_permissions=cls.required_permissions,
            is_read_only=cls.is_read_only,
            version=cls.version,
        )

    def __repr__(self) -> str:
        return f"<Tool name={self.name!r} category={self.category!r}>"


# ── Exceptions ────────────────────────────────────────────────────────────────

class ToolPermissionError(Exception):
    """Raised when a tool caller lacks required permissions."""
    pass


class ToolNotFoundError(Exception):
    """Raised when a requested tool is not registered."""
    pass
