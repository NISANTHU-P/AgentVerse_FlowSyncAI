"""
orchestrator_exceptions.py

Orchestrator-layer exception hierarchy.

All exceptions carry the orchestration_id that raised them so the
caller can correlate errors back to a specific orchestration run.

Hierarchy:
  OrchestratorException                — base for all orchestrator errors
    OrchestratorValidationError        — bad request or missing required fields
    OrchestratorExecutionError         — runtime failure during orchestration
    AgentSelectionError                — no agents could be selected for the request
    ExecutionPlanError                 — plan could not be built or is invalid
    AgentDispatchError                 — agent could not be instantiated or dispatched
    RetryExhaustedError                — all retry attempts for an agent failed
    ContextPropagationError            — context could not be built or merged
    OrchestratorTimeoutError           — orchestration exceeded its time limit
"""

from __future__ import annotations


class OrchestratorException(Exception):
    """Base class for all orchestrator-layer exceptions."""

    def __init__(
        self,
        message: str,
        orchestration_id: str | None = None,
        error_code: str = "ORCHESTRATOR_ERROR",
    ) -> None:
        self.message = message
        self.orchestration_id = orchestration_id
        self.error_code = error_code
        prefix = f"[{orchestration_id}] " if orchestration_id else ""
        super().__init__(f"{prefix}{message}")


class OrchestratorValidationError(OrchestratorException):
    """Raised when the incoming request or context fails validation."""

    def __init__(self, message: str, orchestration_id: str | None = None) -> None:
        super().__init__(message, orchestration_id, "ORCHESTRATOR_VALIDATION_ERROR")


class OrchestratorExecutionError(OrchestratorException):
    """Raised when orchestration fails at runtime for a non-agent reason."""

    def __init__(
        self,
        message: str,
        orchestration_id: str | None = None,
        cause: Exception | None = None,
    ) -> None:
        self.cause = cause
        super().__init__(message, orchestration_id, "ORCHESTRATOR_EXECUTION_ERROR")


class AgentSelectionError(OrchestratorException):
    """Raised when no agents can be selected for the given request."""

    def __init__(self, message: str, orchestration_id: str | None = None) -> None:
        super().__init__(message, orchestration_id, "AGENT_SELECTION_ERROR")


class ExecutionPlanError(OrchestratorException):
    """Raised when an execution plan cannot be built or is structurally invalid."""

    def __init__(self, message: str, orchestration_id: str | None = None) -> None:
        super().__init__(message, orchestration_id, "EXECUTION_PLAN_ERROR")


class AgentDispatchError(OrchestratorException):
    """Raised when an agent cannot be instantiated or dispatched."""

    def __init__(
        self,
        agent_name: str,
        message: str,
        orchestration_id: str | None = None,
    ) -> None:
        self.agent_name = agent_name
        super().__init__(
            f"[{agent_name}] {message}", orchestration_id, "AGENT_DISPATCH_ERROR"
        )


class RetryExhaustedError(OrchestratorException):
    """Raised when all retry attempts for an agent have been exhausted."""

    def __init__(
        self,
        agent_name: str,
        attempts: int,
        last_error: str,
        orchestration_id: str | None = None,
    ) -> None:
        self.agent_name = agent_name
        self.attempts = attempts
        self.last_error = last_error
        super().__init__(
            f"Agent '{agent_name}' failed after {attempts} attempt(s): {last_error}",
            orchestration_id,
            "RETRY_EXHAUSTED",
        )


class ContextPropagationError(OrchestratorException):
    """Raised when the orchestration context cannot be built or merged."""

    def __init__(self, message: str, orchestration_id: str | None = None) -> None:
        super().__init__(message, orchestration_id, "CONTEXT_PROPAGATION_ERROR")


class OrchestratorTimeoutError(OrchestratorException):
    """Raised when the entire orchestration run exceeds its time limit."""

    def __init__(self, orchestration_id: str, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(
            f"Orchestration exceeded timeout of {timeout_seconds}s.",
            orchestration_id,
            "ORCHESTRATOR_TIMEOUT",
        )
