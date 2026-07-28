"""
agents/planning/__init__.py

Importing each agent module triggers @registry.register() at import time.
"""

from app.agents.planning.goal_understanding_agent import GoalUnderstandingAgent
from app.agents.planning.task_decomposition_agent import TaskDecompositionAgent
from app.agents.planning.dependency_analysis_agent import DependencyAnalysisAgent
from app.agents.planning.scheduling_agent import SchedulingAgent
from app.agents.planning.priority_optimization_agent import PriorityOptimizationAgent
from app.agents.planning.resource_allocation_agent import ResourceAllocationAgent

__all__ = [
    "GoalUnderstandingAgent",
    "TaskDecompositionAgent",
    "DependencyAnalysisAgent",
    "SchedulingAgent",
    "PriorityOptimizationAgent",
    "ResourceAllocationAgent",
]
