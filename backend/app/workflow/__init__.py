"""
app/workflow/__init__.py

Workflow Engine public API.

Primary entry points for the rest of the application:
  - WorkflowEngine     — execute, recover, cancel, and inspect workflows
  - WorkflowContext    — shared data envelope for a workflow run
  - WorkflowState      — mutable runtime state (status, steps, outputs)
  - WorkflowRegistry   — register and discover workflow definitions
  - registry           — module-level singleton WorkflowRegistry
  - WorkflowGraphBuilder — fluent LangGraph graph builder
  - WorkflowHistoryEntry — immutable execution record
  - ExecutionTracker   — per-run statistics accumulator
  - CheckpointManager  — save/restore execution state
  - WorkflowEvent types — observability events
  - WorkflowStatus     — lifecycle status enum
  - WorkflowEventType  — event type enum
  - Exceptions         — full exception hierarchy
"""

from app.workflow.workflow_engine import WorkflowEngine
from app.workflow.workflow_context import WorkflowContext
from app.workflow.workflow_state import WorkflowState, WorkflowStatus, StepRecord
from app.workflow.workflow_registry import WorkflowRegistry, WorkflowDefinition, registry
from app.workflow.workflow_history import (
    WorkflowHistoryEntry,
    WorkflowHistoryStore,
    InMemoryWorkflowHistoryStore,
)
from app.workflow.checkpoint_manager import (
    Checkpoint,
    CheckpointManager,
    InMemoryCheckpointManager,
)
from app.workflow.execution_tracker import ExecutionTracker, StepStats
from app.workflow.workflow_events import (
    WorkflowEventType,
    WorkflowEvent,
    WorkflowStartedEvent,
    WorkflowCompletedEvent,
    WorkflowFailedEvent,
    WorkflowCancelledEvent,
    WorkflowPausedEvent,
    WorkflowResumedEvent,
    StepStartedEvent,
    StepCompletedEvent,
    StepFailedEvent,
    StepSkippedEvent,
    StepRetriedEvent,
    CheckpointSavedEvent,
    CheckpointRestoredEvent,
    CheckpointFailedEvent,
)
from app.workflow.workflow_exceptions import (
    WorkflowException,
    WorkflowNotFoundError,
    WorkflowAlreadyRegisteredError,
    WorkflowValidationError,
    WorkflowExecutionError,
    WorkflowTimeoutError,
    WorkflowCancelledError,
    WorkflowCheckpointError,
    WorkflowStateError,
)
from app.workflow.graph.graph_builder import WorkflowGraphBuilder, GraphState

__all__ = [
    # Engine
    "WorkflowEngine",
    # Context & State
    "WorkflowContext",
    "WorkflowState", "WorkflowStatus", "StepRecord",
    # Registry
    "WorkflowRegistry", "WorkflowDefinition", "registry",
    # History
    "WorkflowHistoryEntry", "WorkflowHistoryStore", "InMemoryWorkflowHistoryStore",
    # Checkpoints
    "Checkpoint", "CheckpointManager", "InMemoryCheckpointManager",
    # Tracker
    "ExecutionTracker", "StepStats",
    # Events
    "WorkflowEventType", "WorkflowEvent",
    "WorkflowStartedEvent", "WorkflowCompletedEvent",
    "WorkflowFailedEvent", "WorkflowCancelledEvent",
    "WorkflowPausedEvent", "WorkflowResumedEvent",
    "StepStartedEvent", "StepCompletedEvent",
    "StepFailedEvent", "StepSkippedEvent", "StepRetriedEvent",
    "CheckpointSavedEvent", "CheckpointRestoredEvent", "CheckpointFailedEvent",
    # Exceptions
    "WorkflowException",
    "WorkflowNotFoundError", "WorkflowAlreadyRegisteredError",
    "WorkflowValidationError", "WorkflowExecutionError",
    "WorkflowTimeoutError", "WorkflowCancelledError",
    "WorkflowCheckpointError", "WorkflowStateError",
    # Graph
    "WorkflowGraphBuilder", "GraphState",
]
