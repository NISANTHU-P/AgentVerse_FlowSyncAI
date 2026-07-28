"""
agent_types.py

Canonical type definitions for the FlowSync AI agent framework.

All enums here are the single source of truth across:
  - BaseAgent subclasses
  - AgentRegistry
  - AgentLog model
  - Orchestrator routing
  - API response contracts

Extending the system with a new agent requires only:
  1. Adding a value to AgentType
  2. Creating the agent class
  3. Registering it in the registry
"""

from enum import Enum


class AgentType(str, Enum):
    """
    Canonical identifier for every agent in the FlowSync system.
    String enum so values serialize cleanly to JSON and database columns.
    """
    ORCHESTRATOR           = "orchestrator"
    GOAL_UNDERSTANDING     = "goal_understanding"
    TASK_DECOMPOSITION     = "task_decomposition"
    DEPENDENCY             = "dependency"
    PRIORITY               = "priority"
    TIME_ESTIMATION        = "time_estimation"
    SMART_SCHEDULER        = "smart_scheduler"
    CALENDAR_INTEGRATION   = "calendar_integration"
    FOCUS_MANAGEMENT       = "focus_management"
    CONTEXT_RECOVERY       = "context_recovery"
    NOTIFICATION_REMINDER  = "notification_reminder"
    RESEARCH_ASSISTANT     = "research_assistant"
    PROGRESS_MONITORING    = "progress_monitoring"
    RISK_PREDICTION        = "risk_prediction"
    PRODUCTIVITY_ANALYTICS = "productivity_analytics"
    HABIT_BEHAVIOR         = "habit_behavior"
    TEAM_COLLABORATION     = "team_collaboration"
    COMMUNICATION          = "communication"
    DOCUMENTATION          = "documentation"
    REFLECTION             = "reflection"


class AgentStatus(str, Enum):
    """Execution lifecycle status of a single agent run."""
    PENDING   = "pending"
    RUNNING   = "running"
    SUCCESS   = "success"
    FAILED    = "failed"
    PARTIAL   = "partial"   # Completed with non-fatal warnings
    SKIPPED   = "skipped"   # Orchestrator decided not to invoke
    TIMEOUT   = "timeout"


class AgentTier(str, Enum):
    """
    Logical grouping of agents by their role in the system.
    Used by the Orchestrator to determine invocation order.
    """
    ORCHESTRATION = "orchestration"   # Tier 0 — Orchestrator only
    PLANNING      = "planning"        # Tier 1 — Goal, Decomposition, Dependency, Priority
    SCHEDULING    = "scheduling"      # Tier 2 — Time Estimation, Scheduler, Calendar
    EXECUTION     = "execution"       # Tier 3 — Focus, Context Recovery, Notification
    INTELLIGENCE  = "intelligence"    # Tier 4 — Research, Progress, Risk, Analytics
    LEARNING      = "learning"        # Tier 5 — Habit, Collaboration, Communication
    REPORTING     = "reporting"       # Tier 6 — Documentation, Reflection


# Maps every AgentType to its tier — used by the Orchestrator for phase-based routing
AGENT_TIER_MAP: dict[AgentType, AgentTier] = {
    AgentType.ORCHESTRATOR:           AgentTier.ORCHESTRATION,
    AgentType.GOAL_UNDERSTANDING:     AgentTier.PLANNING,
    AgentType.TASK_DECOMPOSITION:     AgentTier.PLANNING,
    AgentType.DEPENDENCY:             AgentTier.PLANNING,
    AgentType.PRIORITY:               AgentTier.PLANNING,
    AgentType.TIME_ESTIMATION:        AgentTier.SCHEDULING,
    AgentType.SMART_SCHEDULER:        AgentTier.SCHEDULING,
    AgentType.CALENDAR_INTEGRATION:   AgentTier.SCHEDULING,
    AgentType.FOCUS_MANAGEMENT:       AgentTier.EXECUTION,
    AgentType.CONTEXT_RECOVERY:       AgentTier.EXECUTION,
    AgentType.NOTIFICATION_REMINDER:  AgentTier.EXECUTION,
    AgentType.RESEARCH_ASSISTANT:     AgentTier.INTELLIGENCE,
    AgentType.PROGRESS_MONITORING:    AgentTier.INTELLIGENCE,
    AgentType.RISK_PREDICTION:        AgentTier.INTELLIGENCE,
    AgentType.PRODUCTIVITY_ANALYTICS: AgentTier.INTELLIGENCE,
    AgentType.HABIT_BEHAVIOR:         AgentTier.LEARNING,
    AgentType.TEAM_COLLABORATION:     AgentTier.LEARNING,
    AgentType.COMMUNICATION:          AgentTier.LEARNING,
    AgentType.DOCUMENTATION:          AgentTier.REPORTING,
    AgentType.REFLECTION:             AgentTier.REPORTING,
}
