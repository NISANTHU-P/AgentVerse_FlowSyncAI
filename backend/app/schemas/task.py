"""
schemas/task.py

Pydantic v2 schemas for Task request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

_TASK_STATUSES   = {"pending", "in_progress", "completed", "blocked", "cancelled"}
_TASK_PRIORITIES = {"low", "medium", "high", "critical"}

# Valid forward-only status transitions enforced by the service layer
VALID_TRANSITIONS: dict[str, set[str]] = {
    "pending":     {"in_progress", "cancelled"},
    "in_progress": {"completed", "blocked", "cancelled"},
    "blocked":     {"in_progress", "cancelled"},
    "completed":   set(),          # Terminal — no further transitions
    "cancelled":   set(),          # Terminal — no further transitions
}


class TaskCreate(BaseModel):
    goal_id: str = Field(..., min_length=36, max_length=36)
    title: str = Field(..., min_length=1, max_length=255, examples=["Write unit tests"])
    description: str | None = Field(default=None, max_length=5000)
    priority: str = Field(default="medium")
    estimated_hours: float | None = Field(default=None, ge=0)
    start_time: datetime | None = Field(default=None)
    end_time: datetime | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        return v.strip()

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        if v not in _TASK_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(_TASK_PRIORITIES)}.")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("Datetime fields must be timezone-aware.")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> TaskCreate:
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    status: str | None = Field(default=None)
    priority: str | None = Field(default=None)
    estimated_hours: float | None = Field(default=None, ge=0)
    actual_hours: float | None = Field(default=None, ge=0)
    start_time: datetime | None = Field(default=None)
    end_time: datetime | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None and v not in _TASK_STATUSES:
            raise ValueError(f"status must be one of {sorted(_TASK_STATUSES)}.")
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in _TASK_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(_TASK_PRIORITIES)}.")
        return v

    @field_validator("start_time", "end_time")
    @classmethod
    def must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("Datetime fields must be timezone-aware.")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> TaskUpdate:
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class TaskResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    goal_id: str
    title: str
    description: str | None
    status: str
    priority: str
    estimated_hours: float | None
    actual_hours: float | None
    start_time: datetime | None
    end_time: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: str | None = Field(default=None)
    priority: str | None = Field(default=None)
    search: str | None = Field(default=None, max_length=255)
    sort_by: Literal["created_at", "updated_at", "priority", "start_time"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"
