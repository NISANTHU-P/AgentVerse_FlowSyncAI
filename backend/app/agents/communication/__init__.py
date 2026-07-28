"""
agents/communication/__init__.py

Importing each agent module triggers @registry.register() at import time.
"""

from app.agents.communication.team_collaboration_agent import TeamCollaborationAgent
from app.agents.communication.communication_agent import CommunicationAgent
from app.agents.communication.reflection_agent import ReflectionAgent

__all__ = [
    "TeamCollaborationAgent",
    "CommunicationAgent",
    "ReflectionAgent",
]
