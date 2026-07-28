"""
agents/__init__.py

Agent package root.

Imports the registry and triggers registration of all implemented agents
by importing their sub-packages. Each sub-package __init__.py imports
the agent modules, which execute @registry.register() at import time.
"""

from app.agents.base import registry, BaseAgent, AgentType, AgentContext, AgentResult

# Trigger agent registration — order matters: planning → intelligence → execution → communication
import app.agents.planning       # noqa: F401
import app.agents.intelligence   # noqa: F401
import app.agents.execution      # noqa: F401
import app.agents.communication  # noqa: F401

__all__ = ["registry", "BaseAgent", "AgentType", "AgentContext", "AgentResult"]
