"""
schemas/goal.py

Pydantic v2 schemas for Goal request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator

_GOAL_STATUSES  = {"pending", "in_progress", "completed", "cancelled"}
_GOAL_PRIORITIES = {"low", "medium", "high", "critical"}


class GoalCreate(BaseModel):
    project_id: str = Field(..., min_length=36, max_length=36)
    title: str = Field(..., min_length=1, max_length=255, examples=["Implement user auth"])
    description: str | None = Field(default=None, max_length=5000)
    priority: str = Field(default="medium", examples=["high"])
    deadline: datetime | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        return v.strip()

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str) -> str:
        if v not in _GOAL_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(_GOAL_PRIORITIES)}.")
        return v

    @field_validator("deadline")
    @classmethod
    def deadline_must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("deadline must be timezone-aware.")
        return v


class GoalUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    priority: str | None = Field(default=None)
    status: str | None = Field(default=None)
    deadline: datetime | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in _GOAL_PRIORITIES:
            raise ValueError(f"priority must be one of {sorted(_GOAL_PRIORITIES)}.")
        return v

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None and v not in _GOAL_STATUSES:
            raise ValueError(f"status must be one of {sorted(_GOAL_STATUSES)}.")
        return v

    @field_validator("deadline")
    @classmethod
    def deadline_must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("deadline must be timezone-aware.")
        return v


class GoalResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    project_id: str
    title: str
    description: str | None
    priority: str
    status: str
    deadline: datetime | None
    created_at: datetime
    updated_at: datetime


class GoalListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: str | None = Field(default=None)
    priority: str | None = Field(default=None)
    search: str | None = Field(default=None, max_length=255)
    sort_by: Literal["created_at", "updated_at", "deadline", "priority"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"
