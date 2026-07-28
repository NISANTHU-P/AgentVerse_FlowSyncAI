"""
tests/test_failure_handler.py

Unit tests for FailureHandler.
Covers: all FailureCategory classifications, all RecoveryAction paths,
        is_critical flag, retry_exhausted flag, build_failure_report,
        is_retryable_result.
"""

import pytest

from app.orchestrator.failure_handler import (
    FailureHandler, FailureCategory, RecoveryAction,
)
from app.agents.base.agent_result import AgentResult
from app.agents.base.agent_types import AgentType, AgentStatus


@pytest.fixture
def fh():
    return FailureHandler()


def _fail(errors: list[str], status: AgentStatus = AgentStatus.FAILED) -> AgentResult:
    r = AgentResult.failure_result(AgentType.GOAL_UNDERSTANDING, errors[0] if errors else "fail", errors=errors)
    r.status = status
    return r


def _timeout() -> AgentResult:
    return AgentResult.timeout_result(AgentType.GOAL_UNDERSTANDING, 60.0)


# ── Classification ────────────────────────────────────────────────────────────

def test_classify_timeout_as_transient(fh):
    analysis = fh.analyse(_timeout())
    assert analysis.category == FailureCategory.TRANSIENT


def test_classify_rate_limit_as_transient(fh):
    analysis = fh.analyse(_fail(["rate limit exceeded"]))
    assert analysis.category == FailureCategory.TRANSIENT


def test_classify_503_as_transient(fh):
    analysis = fh.analyse(_fail(["503 service unavailable"]))
    assert analysis.category == FailureCategory.TRANSIENT


def test_classify_validation_error(fh):
    analysis = fh.analyse(_fail(["validation error: field required"]))
    assert analysis.category == FailureCategory.VALIDATION


def test_classify_missing_field_as_validation(fh):
    analysis = fh.analyse(_fail(["missing required field: project_id"]))
    # "missing" matches validation, "project_id" matches context — validation wins (checked first)
    assert analysis.category in {FailureCategory.VALIDATION, FailureCategory.CONTEXT}


def test_classify_tool_failure(fh):
    analysis = fh.analyse(_fail(["tool failed: task.get_tasks"]))
    assert analysis.category == FailureCategory.TOOL


def test_classify_context_error(fh):
    analysis = fh.analyse(_fail(["goal_id not provided"]))
    assert analysis.category == FailureCategory.CONTEXT


def test_classify_unknown_as_unexpected(fh):
    analysis = fh.analyse(_fail(["some completely unknown error xyz"]))
    assert analysis.category == FailureCategory.UNEXPECTED


# ── Recovery Actions ──────────────────────────────────────────────────────────

def test_transient_non_critical_recommends_retry(fh):
    analysis = fh.analyse(_timeout(), is_critical=False, retry_exhausted=False)
    assert analysis.recovery_action == RecoveryAction.RETRY


def test_transient_retry_exhausted_non_critical_degrades(fh):
    analysis = fh.analyse(_timeout(), is_critical=False, retry_exhausted=True)
    assert analysis.recovery_action == RecoveryAction.DEGRADE


def test_transient_retry_exhausted_critical_aborts(fh):
    analysis = fh.analyse(_timeout(), is_critical=True, retry_exhausted=True)
    assert analysis.recovery_action == RecoveryAction.ABORT


def test_validation_non_critical_skips(fh):
    analysis = fh.analyse(_fail(["validation error"]), is_critical=False)
    assert analysis.recovery_action == RecoveryAction.SKIP


def test_validation_critical_aborts(fh):
    analysis = fh.analyse(_fail(["validation error"]), is_critical=True)
    assert analysis.recovery_action == RecoveryAction.ABORT


def test_context_error_always_skips(fh):
    analysis = fh.analyse(_fail(["goal_id not provided"]), is_critical=False)
    assert analysis.recovery_action == RecoveryAction.SKIP


def test_unexpected_non_critical_degrades(fh):
    analysis = fh.analyse(_fail(["some unknown error"]), is_critical=False)
    assert analysis.recovery_action == RecoveryAction.DEGRADE


def test_unexpected_critical_aborts(fh):
    analysis = fh.analyse(_fail(["some unknown error"]), is_critical=True)
    assert analysis.recovery_action == RecoveryAction.ABORT


# ── is_retryable ──────────────────────────────────────────────────────────────

def test_is_retryable_result_transient(fh):
    assert fh.is_retryable_result(_timeout()) is True


def test_is_retryable_result_tool_failure(fh):
    assert fh.is_retryable_result(_fail(["tool failed"])) is True


def test_is_retryable_result_validation_is_false(fh):
    assert fh.is_retryable_result(_fail(["validation error"])) is False


def test_is_retryable_result_success_is_false(fh):
    ok = AgentResult.success_result(AgentType.GOAL_UNDERSTANDING, "ok")
    assert fh.is_retryable_result(ok) is False


# ── FailureAnalysis fields ────────────────────────────────────────────────────

def test_analysis_agent_name(fh):
    analysis = fh.analyse(_fail(["error"]))
    assert analysis.agent_name == AgentType.GOAL_UNDERSTANDING.value


def test_analysis_original_errors(fh):
    analysis = fh.analyse(_fail(["err1", "err2"]))
    assert "err1" in analysis.original_errors


def test_analysis_is_retryable_transient(fh):
    analysis = fh.analyse(_timeout(), retry_exhausted=False)
    assert analysis.is_retryable is True


def test_analysis_is_retryable_false_when_exhausted(fh):
    analysis = fh.analyse(_timeout(), retry_exhausted=True)
    assert analysis.is_retryable is False


# ── build_failure_report ──────────────────────────────────────────────────────

def test_build_failure_report_structure(fh):
    analyses = [
        fh.analyse(_timeout(), is_critical=False),
        fh.analyse(_fail(["validation error"]), is_critical=True),
    ]
    report = fh.build_failure_report(analyses, orchestration_id="orch-001")
    assert report["orchestration_id"] == "orch-001"
    assert report["total_failures"] == 2
    assert "categories" in report
    assert "actions" in report
    assert "details" in report
    assert len(report["details"]) == 2


def test_build_failure_report_aborted_flag(fh):
    analyses = [fh.analyse(_fail(["unknown"]), is_critical=True)]
    report = fh.build_failure_report(analyses, orchestration_id="orch-001")
    assert report["aborted"] is True


def test_build_failure_report_not_aborted(fh):
    analyses = [fh.analyse(_timeout(), is_critical=False, retry_exhausted=False)]
    report = fh.build_failure_report(analyses, orchestration_id="orch-001")
    assert report["aborted"] is False
