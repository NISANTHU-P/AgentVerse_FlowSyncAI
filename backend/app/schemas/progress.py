"""
schemas/progress.py

Pydantic v2 schemas for ProgressLog request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class ProgressLogCreate(BaseModel):
    task_id: str = Field(..., min_length=36, max_length=36)
    completion_percentage: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        examples=[45.0],
        description="Task completion percentage (0–100)",
    )
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("completion_percentage")
    @classmethod
    def round_percentage(cls, v: float) -> float:
        """Round to 2 decimal places to avoid floating-point noise."""
        return round(v, 2)


class ProgressLogResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    task_id: str
    completion_percentage: float
    notes: str | None
    logged_at: datetime


class TaskProgressSummary(BaseModel):
    """Aggregated progress view for a task."""
    task_id: str
    latest_percentage: float
    log_count: int
    first_logged_at: datetime | None
    last_logged_at: datetime | None
    logs: list[ProgressLogResponse]
