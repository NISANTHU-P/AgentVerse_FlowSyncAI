from enum import Enum

# ── Application-wide constants ────────────────────────────────────────────────
API_V1_PREFIX = "/api/v1"
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100

# ── Agent identifiers ─────────────────────────────────────────────────────────
class AgentName(str, Enum):
    ORCHESTRATOR          = "orchestrator"
    GOAL_UNDERSTANDING    = "goal_understanding"
    TASK_DECOMPOSITION    = "task_decomposition"
    DEPENDENCY            = "dependency"
    PRIORITY              = "priority"
    TIME_ESTIMATION       = "time_estimation"
    SMART_SCHEDULER       = "smart_scheduler"
    CALENDAR_INTEGRATION  = "calendar_integration"
    FOCUS_MANAGEMENT      = "focus_management"
    CONTEXT_RECOVERY      = "context_recovery"
    NOTIFICATION_REMINDER = "notification_reminder"
    RESEARCH_ASSISTANT    = "research_assistant"
    PROGRESS_MONITORING   = "progress_monitoring"
    RISK_PREDICTION       = "risk_prediction"
    PRODUCTIVITY_ANALYTICS= "productivity_analytics"
    HABIT_BEHAVIOR        = "habit_behavior"
    TEAM_COLLABORATION    = "team_collaboration"
    COMMUNICATION         = "communication"
    DOCUMENTATION         = "documentation"
    REFLECTION            = "reflection"


# ── Task / Project status values ──────────────────────────────────────────────
class TaskStatus(str, Enum):
    PENDING     = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED   = "completed"
    BLOCKED     = "blocked"
    CANCELLED   = "cancelled"


class Priority(str, Enum):
    LOW      = "low"
    MEDIUM   = "medium"
    HIGH     = "high"
    CRITICAL = "critical"
