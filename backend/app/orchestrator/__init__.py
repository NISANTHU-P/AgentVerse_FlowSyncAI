"""
app/orchestrator/__init__.py

Orchestrator package public API.

Primary entry points:
  - Orchestrator          — central coordinator, primary entry point
  - OrchestrationRequest  — input model
  - OrchestrationResult   — output model
  - AgentSelector         — agent selection strategies
  - WorkflowPlanner       — execution plan builder
  - ExecutionManager      — per-run execution tracker
  - AgentDispatcher       — agent instantiation and dispatch
  - RetryManager          — retry policy and backoff
  - FailureHandler        — failure classification and recovery
  - DecisionEngine        — routing and fallback strategy
  - OrchestratorContextManager — shared context management
  - Events                — full event type hierarchy
  - Exceptions            — full exception hierarchy
"""

from app.orchestrator.orchestrator import (
    Orchestrator,
    OrchestrationRequest,
    OrchestrationResult,
)
from app.orchestrator.agent_selector import (
    AgentSelector,
    SelectionResult,
    SelectionStrategy,
)
from app.orchestrator.workflow_planner import (
    WorkflowPlanner,
    ExecutionPlan,
    PlanStep,
)
from app.orchestrator.execution_manager import (
    ExecutionManager,
    AgentExecutionRecord,
    AgentExecutionStatus,
)
from app.orchestrator.agent_dispatcher import AgentDispatcher
from app.orchestrator.retry_manager import (
    RetryManager,
    RetryPolicy,
    DEFAULT_RETRY_POLICY,
    NO_RETRY_POLICY,
    AGGRESSIVE_RETRY_POLICY,
)
from app.orchestrator.failure_handler import (
    FailureHandler,
    FailureAnalysis,
    FailureCategory,
    RecoveryAction,
)
from app.orchestrator.decision_engine import (
    DecisionEngine,
    OrchestrationDecision,
    FallbackStrategy,
)
from app.orchestrator.context_manager import OrchestratorContextManager
from app.orchestrator.orchestrator_events import (
    OrchestratorEventType,
    OrchestratorEvent,
    OrchestrationStartedEvent,
    OrchestrationCompletedEvent,
    OrchestrationFailedEvent,
    AgentsSelectedEvent,
    AgentSkippedEvent,
    PlanCreatedEvent,
    PlanUpdatedEvent,
    AgentStartedEvent,
    AgentCompletedEvent,
    AgentFailedEvent,
    RetryStartedEvent,
    RetryCompletedEvent,
    RetryExhaustedEvent,
    ContextUpdatedEvent,
    DecisionMadeEvent,
)
from app.orchestrator.orchestrator_exceptions import (
    OrchestratorException,
    OrchestratorValidationError,
    OrchestratorExecutionError,
    AgentSelectionError,
    ExecutionPlanError,
    AgentDispatchError,
    RetryExhaustedError,
    ContextPropagationError,
    OrchestratorTimeoutError,
)

__all__ = [
    # Core
    "Orchestrator", "OrchestrationRequest", "OrchestrationResult",
    # Selection
    "AgentSelector", "SelectionResult", "SelectionStrategy",
    # Planning
    "WorkflowPlanner", "ExecutionPlan", "PlanStep",
    # Execution tracking
    "ExecutionManager", "AgentExecutionRecord", "AgentExecutionStatus",
    # Dispatch
    "AgentDispatcher",
    # Retry
    "RetryManager", "RetryPolicy",
    "DEFAULT_RETRY_POLICY", "NO_RETRY_POLICY", "AGGRESSIVE_RETRY_POLICY",
    # Failure
    "FailureHandler", "FailureAnalysis", "FailureCategory", "RecoveryAction",
    # Decision
    "DecisionEngine", "OrchestrationDecision", "FallbackStrategy",
    # Context
    "OrchestratorContextManager",
    # Events
    "OrchestratorEventType", "OrchestratorEvent",
    "OrchestrationStartedEvent", "OrchestrationCompletedEvent",
    "OrchestrationFailedEvent",
    "AgentsSelectedEvent", "AgentSkippedEvent",
    "PlanCreatedEvent", "PlanUpdatedEvent",
    "AgentStartedEvent", "AgentCompletedEvent", "AgentFailedEvent",
    "RetryStartedEvent", "RetryCompletedEvent", "RetryExhaustedEvent",
    "ContextUpdatedEvent", "DecisionMadeEvent",
    # Exceptions
    "OrchestratorException",
    "OrchestratorValidationError", "OrchestratorExecutionError",
    "AgentSelectionError", "ExecutionPlanError",
    "AgentDispatchError", "RetryExhaustedError",
    "ContextPropagationError", "OrchestratorTimeoutError",
]
