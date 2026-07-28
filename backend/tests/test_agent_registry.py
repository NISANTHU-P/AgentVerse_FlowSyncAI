"""
tests/test_agent_registry.py

Unit tests for AgentRegistry.
Covers: register, get, get_or_none, remove, is_registered,
        list_registered, list_by_tier, count, duplicate guard,
        decorator style, and thread-safety smoke test.
"""

import threading
import pytest

from app.agents.base.agent_registry import AgentRegistry
from app.agents.base.agent_types import AgentType, AgentTier
from app.agents.base.exceptions import AgentRegistryException
from tests.conftest import make_mock_agent_class


# ── Fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture
def reg():
    return AgentRegistry()


@pytest.fixture
def agent_cls():
    return make_mock_agent_class(AgentType.GOAL_UNDERSTANDING)


@pytest.fixture
def second_agent_cls():
    return make_mock_agent_class(AgentType.TASK_DECOMPOSITION)


# ── Registration ──────────────────────────────────────────────────────────────

def test_register_and_get(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    assert reg.get(AgentType.GOAL_UNDERSTANDING) is agent_cls


def test_register_duplicate_raises(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    with pytest.raises(AgentRegistryException, match="already registered"):
        reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)


def test_register_duplicate_overwrite(reg, agent_cls, second_agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    # overwrite=True must not raise
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, second_agent_cls, overwrite=True)
    assert reg.get(AgentType.GOAL_UNDERSTANDING) is second_agent_cls


def test_register_decorator(reg):
    @reg.register(AgentType.REFLECTION)
    class _ReflectionAgent(make_mock_agent_class(AgentType.REFLECTION)):
        agent_type = AgentType.REFLECTION

    assert reg.is_registered(AgentType.REFLECTION)
    assert reg.get(AgentType.REFLECTION) is _ReflectionAgent


# ── Retrieval ─────────────────────────────────────────────────────────────────

def test_get_unregistered_raises(reg):
    with pytest.raises(AgentRegistryException):
        reg.get(AgentType.GOAL_UNDERSTANDING)


def test_get_or_none_returns_none(reg):
    assert reg.get_or_none(AgentType.GOAL_UNDERSTANDING) is None


def test_get_or_none_returns_class(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    assert reg.get_or_none(AgentType.GOAL_UNDERSTANDING) is agent_cls


# ── Removal ───────────────────────────────────────────────────────────────────

def test_remove_registered(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    assert reg.remove(AgentType.GOAL_UNDERSTANDING) is True
    assert not reg.is_registered(AgentType.GOAL_UNDERSTANDING)


def test_remove_unregistered_returns_false(reg):
    assert reg.remove(AgentType.GOAL_UNDERSTANDING) is False


# ── Introspection ─────────────────────────────────────────────────────────────

def test_count(reg, agent_cls, second_agent_cls):
    assert reg.count() == 0
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    assert reg.count() == 1
    reg.register_agent(AgentType.TASK_DECOMPOSITION, second_agent_cls)
    assert reg.count() == 2


def test_list_registered(reg, agent_cls, second_agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    reg.register_agent(AgentType.TASK_DECOMPOSITION, second_agent_cls)
    listed = reg.list_registered()
    assert AgentType.GOAL_UNDERSTANDING in listed
    assert AgentType.TASK_DECOMPOSITION in listed


def test_list_by_tier(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    planning = reg.list_by_tier(AgentTier.PLANNING)
    assert AgentType.GOAL_UNDERSTANDING in planning


def test_is_registered_false(reg):
    assert not reg.is_registered(AgentType.GOAL_UNDERSTANDING)


def test_summary(reg, agent_cls):
    reg.register_agent(AgentType.GOAL_UNDERSTANDING, agent_cls)
    s = reg.summary()
    assert "goal_understanding" in s


# ── Thread-safety smoke test ──────────────────────────────────────────────────

def test_concurrent_registration_does_not_corrupt(reg):
    """Register 10 different agents from 10 threads — no exception, correct count."""
    types = list(AgentType)[:10]
    errors: list[Exception] = []

    def register(agent_type: AgentType):
        try:
            cls = make_mock_agent_class(agent_type)
            reg.register_agent(agent_type, cls)
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=register, args=(t,)) for t in types]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert reg.count() == len(types)
