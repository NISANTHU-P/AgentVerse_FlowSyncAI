"""
exceptions.py

Agent-specific exception hierarchy for FlowSync AI.

Design principles:
  - Every exception carries the agent_name that raised it.
  - Exceptions are granular enough for the Orchestrator to decide
    whether to retry, skip, or abort the pipeline.
  - All exceptions inherit from AgentException so callers can catch
    the base type when they don't need granularity.
"""

from app.agents.base.agent_types import AgentType


class AgentException(Exception):
    """
    Base class for all agent-layer exceptions.
    Carries the originating agent name and an optional error code
    for programmatic handling by the Orchestrator.
    """
    def __init__(
        self,
        agent_name: str | AgentType,
        message: str,
        error_code: str = "AGENT_ERROR",
    ) -> None:
        self.agent_name = str(agent_name)
        self.message = message
        self.error_code = error_code
        super().__init__(f"[{self.agent_name}] {message}")


class AgentValidationException(AgentException):
    """
    Raised when an agent's validate() step rejects its input context.
    The Orchestrator should NOT retry — the input itself is invalid.

    Example: Task Decomposition Agent receives a goal_id that does not
    exist in the database.
    """
    def __init__(self, agent_name: str | AgentType, message: str) -> None:
        super().__init__(agent_name, message, error_code="AGENT_VALIDATION_ERROR")


class AgentExecutionException(AgentException):
    """
    Raised when an agent's execute() step fails at runtime.
    The Orchestrator may retry depending on the cause.

    Example: LLM API returns a 500 error mid-execution.
    """
    def __init__(
        self,
        agent_name: str | AgentType,
        message: str,
        cause: Exception | None = None,
    ) -> None:
        self.cause = cause
        super().__init__(agent_name, message, error_code="AGENT_EXECUTION_ERROR")


class AgentTimeoutException(AgentException):
    """
    Raised when an agent exceeds its configured execution time limit.
    The Orchestrator should mark the result as TIMEOUT and continue
    the pipeline with degraded output.

    Example: Research Assistant Agent LLM call takes > 30 seconds.
    """
    def __init__(
        self,
        agent_name: str | AgentType,
        timeout_seconds: float,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(
            agent_name,
            f"Execution exceeded timeout of {timeout_seconds}s.",
            error_code="AGENT_TIMEOUT",
        )


class AgentMemoryException(AgentException):
    """
    Raised when a memory read/write/search operation fails.
    Agents should degrade gracefully — memory failure should not
    abort the entire pipeline unless the agent strictly requires it.

    Example: ChromaDB collection is unavailable during retrieval.
    """
    def __init__(self, agent_name: str | AgentType, message: str) -> None:
        super().__init__(agent_name, message, error_code="AGENT_MEMORY_ERROR")


class AgentRegistryException(Exception):
    """
    Raised by AgentRegistry for registration and lookup errors.
    Not an AgentException subclass — registry errors are infrastructure
    failures, not agent execution failures.
    """
    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)
