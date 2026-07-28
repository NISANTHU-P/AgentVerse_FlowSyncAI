"""
execution/schemas.py

Pydantic output models for execution agents.
Only models not already present in shared/schemas.py or intelligence/schemas.py.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


# ── ProgressMonitoringAgent ───────────────────────────────────────────────────

class TaskProgressItem(BaseModel):
    task_id: str
    title: str
    status: str
    completion_percentage: float = 0.0
    is_overdue: bool = False
    estimated_hours: float = 0.0
    actual_hours: float = 0.0


class ProgressMonitoringSummary(BaseModel):
    total_tasks: int = 0
    completed: int = 0
    in_progress: int = 0
    blocked: int = 0
    overdue: int = 0
    completion_percentage: float = 0.0
    task_items: list[TaskProgressItem] = Field(default_factory=list)
    insights: list[str] = Field(default_factory=list)


# ── CalendarIntegrationAgent ──────────────────────────────────────────────────

class ConflictItem(BaseModel):
    event_title: str
    conflict_start: str
    conflict_end: str
    conflicting_task: str = ""
    severity: str = "medium"  # low | medium | high


class TimeSlot(BaseModel):
    date: str
    start_time: str
    end_time: str
    duration_hours: float
    notes: str = ""


class CalendarAnalysisResult(BaseModel):
    conflicts: list[ConflictItem] = Field(default_factory=list)
    available_slots: list[TimeSlot] = Field(default_factory=list)
    schedule_adjustments: list[str] = Field(default_factory=list)
    conflict_count: int = 0
    busiest_day: str = ""


# ── NotificationReminderAgent ─────────────────────────────────────────────────

class NotificationItem(BaseModel):
    title: str
    message: str
    notification_type: str  # reminder | deadline_warning | risk_alert | daily_summary
    priority: str = "normal"  # low | normal | high | urgent
    related_task_id: str = ""
    related_project_id: str = ""


class NotificationBatch(BaseModel):
    notifications: list[NotificationItem] = Field(default_factory=list)
    sent_count: int = 0
    skipped_count: int = 0
    summary: str = ""


# ── DocumentationAgent ────────────────────────────────────────────────────────

class DocumentationResult(BaseModel):
    title: str
    content: str
    doc_type: str  # summary | report | meeting_notes | changelog
    tags: list[str] = Field(default_factory=list)
    document_id: str = ""
    word_count: int = 0
