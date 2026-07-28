"""
failure_handler.py

Classifies agent failures and generates recovery actions.

Responsibilities:
  - Classify every AgentResult failure into a FailureCategory.
  - Determine the appropriate RecoveryAction for each category.
  - Generate a human-readable failure report for logging and history.
  - Never contain retry logic (that is RetryManager's job).
  - Never contain agent logic.

Failure categories:
  TRANSIENT     — LLM API errors, timeouts, rate limits → retry
  VALIDATION    — Bad input, missing required fields → skip or abort
  TOOL_FAILURE  — Tool execution error → skip or degrade
  CONTEXT       — Missing context data → skip
  UNEXPECTED    — Unknown errors → abort or skip

Recovery actions:
  RETRY         — Re-dispatch the agent (RetryManager decides when)
  SKIP          — Skip this agent, continue with remaining plan
  DEGRADE       — Continue with partial/empty output from this agent
  ABORT         — Stop the entire orchestration run
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any

from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentStatus
from app.core.logging import get_logger

logger = get_logger(__name__)


class FailureCategory(str, Enum):
    TRANSIENT   = "transient"    # Retryable: LLM errors, timeouts, rate limits
    VALIDATION  = "validation"   # Not retryable: bad input, missing fields
    TOOL        = "tool"         # Partial retry: tool execution failure
    CONTEXT     = "context"      # Not retryable: missing required context
    UNEXPECTED  = "unexpected"   # Unknown — conservative handling


class RecoveryAction(str, Enum):
    RETRY   = "retry"    # Re-dispatch the agent
    SKIP    = "skip"     # Skip this agent, continue pipeline
    DEGRADE = "degrade"  # Continue with empty/partial output
    ABORT   = "abort"    # Stop the entire orchestration


@dataclass(frozen=True)
class FailureAnalysis:
    """
    Result of analysing a single agent failure.

    Produced by FailureHandler.analyse() and consumed by the Orchestrator
    to decide what to do next.
    """
    agent_name: str
    category: FailureCategory
    recovery_action: RecoveryAction
    reason: str
    is_retryable: bool
    original_errors: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "agent_name": self.agent_name,
            "category": self.category.value,
            "recovery_action": self.recovery_action.value,
            "reason": self.reason,
            "is_retryable": self.is_retryable,
            "errors": self.original_errors,
        }


# ── Keyword classifiers ───────────────────────────────────────────────────────

_TRANSIENT_SIGNALS = frozenset({
    "rate limit", "quota", "503", "500", "timeout", "unavailable",
    "connection", "network", "retry", "overloaded", "too many requests",
})

_VALIDATION_SIGNALS = frozenset({
    "validation", "required", "missing", "invalid", "not found",
    "does not exist", "must be set", "field required",
})

_TOOL_SIGNALS = frozenset({
    "tool", "tool failed", "tool error", "tool not found",
    "tool permission", "tool execution",
})

_CONTEXT_SIGNALS = frozenset({
    "context", "project_id", "goal_id", "task_id", "user_id",
    "not injected", "not provided",
})


def _matches(text: str, signals: frozenset[str]) -> bool:
    lower = text.lower()
    return any(s in lower for s in signals)


# ── Failure Handler ───────────────────────────────────────────────────────────

class FailureHandler:
    """
    Classifies agent failures and recommends recovery actions.

    Stateless — one instance is shared across the entire orchestrator.
    All methods are synchronous (classification requires no I/O).
    """

    def analyse(
        self,
        result: AgentResult,
        *,
        is_critical: bool = False,
        retry_exhausted: bool = False,
    ) -> FailureAnalysis:
        """
        Analyse a failed AgentResult and return a FailureAnalysis.

        Args:
            result:          The failed AgentResult from BaseAgent.run().
            is_critical:     If True, ABORT instead of SKIP on non-retryable failures.
            retry_exhausted: If True, treat as permanent failure regardless of category.
        """
        agent_name = result.agent_name
        error_text = " ".join(result.errors)

        category = self._classify(result, error_text)
        action = self._recommend_action(
            category,
            result.status,
            is_critical=is_critical,
            retry_exhausted=retry_exhausted,
        )
        is_retryable = (
            category in {FailureCategory.TRANSIENT, FailureCategory.TOOL}
            and not retry_exhausted
        )

        reason = self._build_reason(category, action, result)

        analysis = FailureAnalysis(
            agent_name=agent_name,
            category=category,
            recovery_action=action,
            reason=reason,
            is_retryable=is_retryable,
            original_errors=list(result.errors),
        )

        logger.warning(
            "Failure analysed | agent=%s | category=%s | action=%s | reason=%s",
            agent_name, category.value, action.value, reason,
        )
        return analysis

    def is_retryable_result(self, result: AgentResult) -> bool:
        """Quick check — does this result warrant a retry attempt?"""
        if result.status not in {AgentStatus.FAILED, AgentStatus.TIMEOUT}:
            return False
        error_text = " ".join(result.errors)
        category = self._classify(result, error_text)
        return category in {FailureCategory.TRANSIENT, FailureCategory.TOOL}

    def build_failure_report(
        self,
        analyses: list[FailureAnalysis],
        orchestration_id: str,
    ) -> dict[str, Any]:
        """
        Build a structured failure report for history and logging.
        Called by the Orchestrator at the end of a run.
        """
        # Single pass instead of 2×(len(FailureCategory)+len(RecoveryAction)) passes
        categories: dict[str, int] = {cat.value: 0 for cat in FailureCategory}
        actions: dict[str, int] = {act.value: 0 for act in RecoveryAction}
        aborted = False
        for a in analyses:
            categories[a.category.value] += 1
            actions[a.recovery_action.value] += 1
            if a.recovery_action == RecoveryAction.ABORT:
                aborted = True
        return {
            "orchestration_id": orchestration_id,
            "total_failures": len(analyses),
            "aborted": aborted,
            "categories": categories,
            "actions": actions,
            "details": [a.to_dict() for a in analyses],
        }

    # ── Private ───────────────────────────────────────────────────────────────

    def _classify(self, result: AgentResult, error_text: str) -> FailureCategory:
        if result.status == AgentStatus.TIMEOUT:
            return FailureCategory.TRANSIENT

        if _matches(error_text, _VALIDATION_SIGNALS):
            return FailureCategory.VALIDATION

        if _matches(error_text, _CONTEXT_SIGNALS):
            return FailureCategory.CONTEXT

        if _matches(error_text, _TOOL_SIGNALS):
            return FailureCategory.TOOL

        if _matches(error_text, _TRANSIENT_SIGNALS):
            return FailureCategory.TRANSIENT

        return FailureCategory.UNEXPECTED

    def _recommend_action(
        self,
        category: FailureCategory,
        status: AgentStatus,
        *,
        is_critical: bool,
        retry_exhausted: bool,
    ) -> RecoveryAction:
        if retry_exhausted:
            return RecoveryAction.ABORT if is_critical else RecoveryAction.DEGRADE

        if category == FailureCategory.TRANSIENT:
            return RecoveryAction.RETRY

        if category == FailureCategory.TOOL:
            return RecoveryAction.RETRY

        if category == FailureCategory.VALIDATION:
            return RecoveryAction.ABORT if is_critical else RecoveryAction.SKIP

        if category == FailureCategory.CONTEXT:
            return RecoveryAction.SKIP

        # UNEXPECTED
        return RecoveryAction.ABORT if is_critical else RecoveryAction.DEGRADE

    def _build_reason(
        self,
        category: FailureCategory,
        action: RecoveryAction,
        result: AgentResult,
    ) -> str:
        first_error = result.errors[0] if result.errors else result.message
        return (
            f"Category={category.value} | "
            f"Status={result.status.value} | "
            f"Action={action.value} | "
            f"Error={first_error[:120]}"
        )
