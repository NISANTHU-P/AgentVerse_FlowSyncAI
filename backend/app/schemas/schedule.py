"""
schemas/schedule.py

Pydantic v2 schemas for Schedule request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

_SCHEDULE_STATUSES = {"scheduled", "completed", "skipped", "rescheduled"}


class ScheduleBlockCreate(BaseModel):
    """
    Manual schedule block creation.
    AI-generated blocks will use the same schema via the Smart Scheduler Agent.
    """
    project_id: str = Field(..., min_length=36, max_length=36)
    task_id: str = Field(..., min_length=36, max_length=36)
    scheduled_start: datetime = Field(..., examples=["2025-08-01T09:00:00Z"])
    scheduled_end: datetime = Field(..., examples=["2025-08-01T11:00:00Z"])

    @field_validator("scheduled_start", "scheduled_end")
    @classmethod
    def must_be_aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Datetime must be timezone-aware (include UTC offset).")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> ScheduleBlockCreate:
        if self.scheduled_end <= self.scheduled_start:
            raise ValueError("scheduled_end must be after scheduled_start.")
        return self


class ScheduleBlockUpdate(BaseModel):
    scheduled_start: datetime | None = Field(default=None)
    scheduled_end: datetime | None = Field(default=None)
    status: str | None = Field(default=None)

    @field_validator("scheduled_start", "scheduled_end")
    @classmethod
    def must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("Datetime must be timezone-aware.")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None and v not in _SCHEDULE_STATUSES:
            raise ValueError(f"status must be one of {sorted(_SCHEDULE_STATUSES)}.")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> ScheduleBlockUpdate:
        if (
            self.scheduled_start is not None
            and self.scheduled_end is not None
            and self.scheduled_end <= self.scheduled_start
        ):
            raise ValueError("scheduled_end must be after scheduled_start.")
        return self


class ScheduleResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    task_id: str
    scheduled_start: datetime
    scheduled_end: datetime
    status: str


class ScheduleListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    project_id: str | None = Field(default=None)
    status: str | None = Field(default=None)
    from_date: datetime | None = Field(default=None)
    to_date: datetime | None = Field(default=None)
    sort_order: Literal["asc", "desc"] = "asc"


class ConflictInfo(BaseModel):
    """Describes a detected scheduling conflict."""
    conflicting_schedule_id: str
    conflicting_task_id: str
    overlap_start: datetime
    overlap_end: datetime
