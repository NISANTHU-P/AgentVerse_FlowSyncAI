"""
retry_manager.py

Configurable retry policy with exponential backoff for agent failures.

Responsibilities:
  - Determine whether a failed AgentResult is retryable.
  - Calculate the delay before the next attempt.
  - Track attempt counts per agent per orchestration run.
  - Enforce maximum retry limits.
  - Never contain agent logic — only retry policy.

Retry policy:
  - Only AgentStatus.FAILED and AgentStatus.TIMEOUT are retried.
  - AgentStatus.SKIPPED and validation failures are NOT retried.
  - Delay = base_delay * (backoff_multiplier ** (attempt - 1)), capped at max_delay.
  - Each RetryPolicy instance is scoped to one orchestration run.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentStatus
from app.core.logging import get_logger

logger = get_logger(__name__)

# AgentStatus values that are eligible for retry
_RETRYABLE_STATUSES: frozenset[AgentStatus] = frozenset({
    AgentStatus.FAILED,
    AgentStatus.TIMEOUT,
})

# AgentStatus values that must never be retried
_NON_RETRYABLE_STATUSES: frozenset[AgentStatus] = frozenset({
    AgentStatus.SUCCESS,
    AgentStatus.PARTIAL,
    AgentStatus.SKIPPED,
})


@dataclass
class RetryPolicy:
    """
    Immutable retry configuration.

    Attributes:
        max_attempts:        Maximum total attempts (1 = no retry).
        base_delay_seconds:  Initial delay before first retry.
        backoff_multiplier:  Multiplier applied to delay on each attempt.
        max_delay_seconds:   Upper bound on computed delay.
        retryable_statuses:  Override the default retryable status set.
    """
    max_attempts: int = 3
    base_delay_seconds: float = 1.0
    backoff_multiplier: float = 2.0
    max_delay_seconds: float = 30.0
    retryable_statuses: frozenset[AgentStatus] = field(
        default_factory=lambda: _RETRYABLE_STATUSES
    )

    def delay_for_attempt(self, attempt: int) -> float:
        """
        Return the delay in seconds before the given attempt number.

        attempt=1 → 0.0 (first try, no delay)
        attempt=2 → base_delay
        attempt=3 → base_delay * multiplier
        """
        if attempt <= 1:
            return 0.0
        raw = self.base_delay_seconds * (self.backoff_multiplier ** (attempt - 2))
        return min(raw, self.max_delay_seconds)

    def is_retryable(self, result: AgentResult) -> bool:
        """Return True if the result status warrants a retry attempt."""
        return result.status in self.retryable_statuses

    def has_attempts_remaining(self, current_attempt: int) -> bool:
        """Return True if another attempt is allowed."""
        return current_attempt < self.max_attempts


# ── Default policies ──────────────────────────────────────────────────────────

DEFAULT_RETRY_POLICY = RetryPolicy(
    max_attempts=3,
    base_delay_seconds=1.0,
    backoff_multiplier=2.0,
    max_delay_seconds=30.0,
)

NO_RETRY_POLICY = RetryPolicy(max_attempts=1)

AGGRESSIVE_RETRY_POLICY = RetryPolicy(
    max_attempts=5,
    base_delay_seconds=0.5,
    backoff_multiplier=1.5,
    max_delay_seconds=15.0,
)


# ── Retry Manager ─────────────────────────────────────────────────────────────

class RetryManager:
    """
    Stateful retry manager for a single orchestration run.

    Tracks attempt counts per agent and applies the configured policy.
    One instance is created per orchestration run by the Orchestrator.

    Usage:
        manager = RetryManager(policy=DEFAULT_RETRY_POLICY)

        # After a failed agent result:
        if manager.should_retry("goal_understanding", result):
            delay = manager.next_delay("goal_understanding")
            await asyncio.sleep(delay)
            attempt = manager.increment("goal_understanding")
            # re-dispatch agent
        else:
            # handle permanent failure
    """

    def __init__(
        self,
        orchestration_id: str,
        policy: RetryPolicy | None = None,
        # Per-agent policy overrides: agent_name → RetryPolicy
        agent_overrides: dict[str, RetryPolicy] | None = None,
    ) -> None:
        self._orchestration_id = orchestration_id
        self._default_policy = policy or DEFAULT_RETRY_POLICY
        self._agent_overrides: dict[str, RetryPolicy] = agent_overrides or {}
        # agent_name → current attempt number (starts at 1)
        self._attempts: dict[str, int] = {}

    # ── Public API ────────────────────────────────────────────────────────────

    def should_retry(self, agent_name: str, result: AgentResult) -> bool:
        """
        Return True if the agent should be retried given its result.

        Checks both retryability of the status and remaining attempts.
        """
        policy = self._policy_for(agent_name)
        current = self._attempts.get(agent_name, 1)

        if not policy.is_retryable(result):
            logger.debug(
                "No retry | agent=%s | status=%s | not retryable",
                agent_name, result.status.value,
            )
            return False

        if not policy.has_attempts_remaining(current):
            logger.info(
                "No retry | agent=%s | attempts=%d/%d exhausted",
                agent_name, current, policy.max_attempts,
            )
            return False

        return True

    def increment(self, agent_name: str) -> int:
        """
        Increment the attempt counter for an agent.
        Returns the new attempt number.
        """
        current = self._attempts.get(agent_name, 1)
        self._attempts[agent_name] = current + 1
        return current + 1

    def current_attempt(self, agent_name: str) -> int:
        """Return the current attempt number (1-based)."""
        return self._attempts.get(agent_name, 1)

    def next_delay(self, agent_name: str) -> float:
        """Return the delay in seconds before the next retry attempt."""
        policy = self._policy_for(agent_name)
        next_attempt = self._attempts.get(agent_name, 1) + 1
        return policy.delay_for_attempt(next_attempt)

    async def wait(self, agent_name: str) -> None:
        """Sleep for the computed backoff delay before the next retry."""
        delay = self.next_delay(agent_name)
        if delay > 0:
            logger.info(
                "Retry backoff | orchestration=%s | agent=%s | delay=%.1fs",
                self._orchestration_id, agent_name, delay,
            )
            await asyncio.sleep(delay)

    def max_attempts_for(self, agent_name: str) -> int:
        return self._policy_for(agent_name).max_attempts

    def attempts_summary(self) -> dict[str, int]:
        """Return a snapshot of all attempt counts."""
        return dict(self._attempts)

    # ── Private ───────────────────────────────────────────────────────────────

    def _policy_for(self, agent_name: str) -> RetryPolicy:
        return self._agent_overrides.get(agent_name, self._default_policy)
