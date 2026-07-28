"""
shared/schemas.py

Common Pydantic output models shared across planning agents.
These are the structured shapes that agents parse from LLM JSON responses.
"""

from __future__ import annotations

from typing import Any
from pydantic import BaseModel, Field


class GoalAnalysis(BaseModel):
    objective: str
    scope: str
    constraints: list[str] = Field(default_factory=list)
    success_criteria: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    estimated_complexity: str  # low | medium | high | very_high
    category: str = "other"
    priority: str = "medium"
    estimated_duration_days: int = 0
    confidence_score: float = 0.8


class TaskItem(BaseModel):
    title: str
    description: str
    estimated_hours: float
    priority: str = "medium"
    suggested_order: int = 1
    depends_on_titles: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    can_parallelize: bool = False


class TaskDecompositionResult(BaseModel):
    tasks: list[TaskItem] = Field(default_factory=list)
    total_estimated_hours: float = 0.0
    milestones: list[str] = Field(default_factory=list)


class DependencyEdge(BaseModel):
    task_title: str
    hard_depends_on: list[str] = Field(default_factory=list)
    soft_depends_on: list[str] = Field(default_factory=list)
    can_run_parallel_with: list[str] = Field(default_factory=list)
    critical_path: bool = False


class DependencyAnalysisResult(BaseModel):
    edges: list[DependencyEdge] = Field(default_factory=list)
    critical_path_tasks: list[str] = Field(default_factory=list)
    blocked_tasks: list[str] = Field(default_factory=list)
    parallelizable_groups: list[list[str]] = Field(default_factory=list)


class ScheduledBlock(BaseModel):
    task_title: str
    scheduled_start: str
    scheduled_end: str
    date: str
    session_type: str = "focus"
    notes: str = ""


class ScheduleResult(BaseModel):
    blocks: list[ScheduledBlock] = Field(default_factory=list)
    estimated_completion_date: str = ""
    total_scheduled_hours: float = 0.0
    calendar_suggestions: list[str] = Field(default_factory=list)


class PrioritizedTask(BaseModel):
    title: str
    priority_score: float
    priority_label: str  # critical | high | medium | low
    reasoning: str
    deadline_factor: float = 0.0
    effort_factor: float = 0.0
    dependency_factor: float = 0.0
    importance_factor: float = 0.0
    urgency_factor: float = 0.0


class ResourceAllocation(BaseModel):
    task_title: str
    recommended_daily_hours: float
    focus_type: str  # deep | shallow | collaborative
    parallel_opportunities: list[str] = Field(default_factory=list)
    notes: str = ""
