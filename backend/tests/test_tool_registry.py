"""
tests/test_tool_registry.py

Unit tests for ToolRegistry.
Covers: singleton, register, register_many, execute, get, has,
        unregister, list_by_category, ToolNotFoundError, concurrency.
"""

import threading
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.ai.tools.tool_registry import ToolRegistry
from app.ai.tools.base_tool import ToolInput, ToolResult, ToolNotFoundError


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_tool(name: str, category: str = "test", succeed: bool = True) -> MagicMock:
    tool = MagicMock()
    tool.name = name
    tool.category = category
    tool.required_permissions = []
    tool.is_read_only = True
    if succeed:
        tool.run = AsyncMock(return_value=ToolResult.ok(data={"ok": True}, tool_name=name))
    else:
        tool.run = AsyncMock(return_value=ToolResult.fail(error="boom", tool_name=name))
    return tool


def _input(user_id: str = "u1") -> ToolInput:
    return ToolInput(user_id=user_id)


# ── Singleton ─────────────────────────────────────────────────────────────────

def test_singleton_returns_same_instance():
    a = ToolRegistry.get_instance()
    b = ToolRegistry.get_instance()
    assert a is b


def test_reset_creates_new_instance():
    a = ToolRegistry.get_instance()
    ToolRegistry.reset()
    b = ToolRegistry.get_instance()
    assert a is not b


# ── Registration ──────────────────────────────────────────────────────────────

def test_register_single_tool():
    reg = ToolRegistry.get_instance()
    tool = _make_tool("task.get")
    reg.register(tool)
    assert reg.has("task.get")
    assert reg.count == 1


def test_register_overwrites_existing():
    reg = ToolRegistry.get_instance()
    t1 = _make_tool("task.get")
    t2 = _make_tool("task.get")
    reg.register(t1)
    reg.register(t2)
    assert reg.get("task.get") is t2


def test_register_many_atomic():
    reg = ToolRegistry.get_instance()
    tools = [_make_tool(f"tool.{i}") for i in range(5)]
    reg.register_many(tools)
    assert reg.count == 5
    for i in range(5):
        assert reg.has(f"tool.{i}")


def test_unregister_existing():
    reg = ToolRegistry.get_instance()
    reg.register(_make_tool("task.del"))
    assert reg.unregister("task.del") is True
    assert not reg.has("task.del")


def test_unregister_missing_returns_false():
    reg = ToolRegistry.get_instance()
    assert reg.unregister("nonexistent") is False


# ── Execution ─────────────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_execute_success():
    reg = ToolRegistry.get_instance()
    reg.register(_make_tool("task.run", succeed=True))
    result = await reg.execute("task.run", _input())
    assert result.success is True


@pytest.mark.asyncio
async def test_execute_tool_failure_propagates():
    reg = ToolRegistry.get_instance()
    reg.register(_make_tool("task.fail", succeed=False))
    result = await reg.execute("task.fail", _input())
    assert result.success is False
    assert result.error == "boom"


@pytest.mark.asyncio
async def test_execute_not_found_raises():
    reg = ToolRegistry.get_instance()
    with pytest.raises(ToolNotFoundError):
        await reg.execute("nonexistent.tool", _input())


# ── Discovery ─────────────────────────────────────────────────────────────────

def test_list_by_category():
    reg = ToolRegistry.get_instance()
    reg.register(_make_tool("task.a", category="task"))
    reg.register(_make_tool("task.b", category="task"))
    reg.register(_make_tool("cal.a", category="calendar"))
    task_tools = reg.list_by_category("task")
    assert len(task_tools) == 2
    cal_tools = reg.list_by_category("calendar")
    assert len(cal_tools) == 1


def test_get_raises_for_missing():
    reg = ToolRegistry.get_instance()
    with pytest.raises(ToolNotFoundError):
        reg.get("missing.tool")


def test_categories():
    reg = ToolRegistry.get_instance()
    reg.register(_make_tool("a.x", category="alpha"))
    reg.register(_make_tool("b.x", category="beta"))
    cats = reg.categories()
    assert "alpha" in cats
    assert "beta" in cats


# ── Concurrency ───────────────────────────────────────────────────────────────

def test_concurrent_register_many_no_corruption():
    """Two threads calling register_many simultaneously must not corrupt state."""
    reg = ToolRegistry.get_instance()
    errors: list[Exception] = []

    def worker(prefix: str):
        try:
            tools = [_make_tool(f"{prefix}.{i}") for i in range(10)]
            reg.register_many(tools)
        except Exception as exc:
            errors.append(exc)

    t1 = threading.Thread(target=worker, args=("alpha",))
    t2 = threading.Thread(target=worker, args=("beta",))
    t1.start(); t2.start()
    t1.join(); t2.join()

    assert not errors
    assert reg.count >= 20
