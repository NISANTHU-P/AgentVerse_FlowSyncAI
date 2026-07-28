"""
workflow_exceptions.py

Workflow-layer exception hierarchy.

All exceptions carry the workflow_id that raised them so the engine
can correlate errors back to a specific execution without inspecting
the full stack trace.

Hierarchy:
  WorkflowException                  — base for all workflow errors
    WorkflowNotFoundError            — registry lookup miss
    WorkflowAlreadyRegisteredError   — duplicate registration
    WorkflowValidationError          — bad definition or bad input
    WorkflowExecutionError           — runtime failure inside a step
    WorkflowTimeoutError             — wall-clock limit exceeded
    WorkflowCancelledError           — explicit cancellation
    WorkflowCheckpointError          — save/restore failure
    WorkflowStateError               — illegal state transition
"""

from __future__ import annotations


class WorkflowException(Exception):
    """Base class for all workflow-layer exceptions."""

    def __init__(
        self,
        message: str,
        workflow_id: str | None = None,
        error_code: str = "WORKFLOW_ERROR",
    ) -> None:
        self.message = message
        self.workflow_id = workflow_id
        self.error_code = error_code
        prefix = f"[{workflow_id}] " if workflow_id else ""
        super().__init__(f"{prefix}{message}")


class WorkflowNotFoundError(WorkflowException):
    """Raised when a workflow name or ID cannot be resolved in the registry."""

    def __init__(self, identifier: str) -> None:
        super().__init__(
            message=f"Workflow '{identifier}' is not registered.",
            error_code="WORKFLOW_NOT_FOUND",
        )


class WorkflowAlreadyRegisteredError(WorkflowException):
    """Raised when attempting to register a workflow name that already exists."""

    def __init__(self, name: str) -> None:
        super().__init__(
            message=f"Workflow '{name}' is already registered.",
            error_code="WORKFLOW_ALREADY_REGISTERED",
        )


class WorkflowValidationError(WorkflowException):
    """Raised when a workflow definition or its input context fails validation."""

    def __init__(self, message: str, workflow_id: str | None = None) -> None:
        super().__init__(
            message=message,
            workflow_id=workflow_id,
            error_code="WORKFLOW_VALIDATION_ERROR",
        )


class WorkflowExecutionError(WorkflowException):
    """Raised when a step inside a workflow fails at runtime."""

    def __init__(
        self,
        message: str,
        workflow_id: str | None = None,
        step: str | None = None,
        cause: Exception | None = None,
    ) -> None:
        self.step = step
        self.cause = cause
        super().__init__(
            message=message,
            workflow_id=workflow_id,
            error_code="WORKFLOW_EXECUTION_ERROR",
        )


class WorkflowTimeoutError(WorkflowException):
    """Raised when a workflow exceeds its configured wall-clock time limit."""

    def __init__(self, workflow_id: str, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(
            message=f"Workflow exceeded timeout of {timeout_seconds}s.",
            workflow_id=workflow_id,
            error_code="WORKFLOW_TIMEOUT",
        )


class WorkflowCancelledError(WorkflowException):
    """Raised when a workflow is explicitly cancelled by the caller."""

    def __init__(self, workflow_id: str, reason: str = "Cancelled by caller.") -> None:
        self.reason = reason
        super().__init__(
            message=reason,
            workflow_id=workflow_id,
            error_code="WORKFLOW_CANCELLED",
        )


class WorkflowCheckpointError(WorkflowException):
    """Raised when a checkpoint save or restore operation fails."""

    def __init__(self, message: str, workflow_id: str | None = None) -> None:
        super().__init__(
            message=message,
            workflow_id=workflow_id,
            error_code="WORKFLOW_CHECKPOINT_ERROR",
        )


class WorkflowStateError(WorkflowException):
    """Raised when an illegal state transition is attempted."""

    def __init__(
        self,
        workflow_id: str,
        current: str,
        attempted: str,
    ) -> None:
        super().__init__(
            message=f"Cannot transition from '{current}' to '{attempted}'.",
            workflow_id=workflow_id,
            error_code="WORKFLOW_STATE_ERROR",
        )
