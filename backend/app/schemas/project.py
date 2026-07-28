"""
schemas/project.py

Pydantic v2 schemas for Project request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

_PROJECT_STATUSES = {"active", "completed", "archived", "on_hold"}


class ProjectCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255, examples=["Launch Website"])
    description: str | None = Field(default=None, max_length=5000)
    deadline: datetime | None = Field(default=None, examples=["2025-12-31T23:59:59Z"])

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str) -> str:
        return v.strip()

    @field_validator("deadline")
    @classmethod
    def deadline_must_be_future(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return v
        from datetime import timezone
        now = datetime.now(tz=timezone.utc)
        if v.tzinfo is None:
            raise ValueError("deadline must be timezone-aware (include UTC offset).")
        if v <= now:
            raise ValueError("deadline must be a future date.")
        return v


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    status: str | None = Field(default=None)
    deadline: datetime | None = Field(default=None)

    @field_validator("title")
    @classmethod
    def strip_title(cls, v: str | None) -> str | None:
        return v.strip() if v else None

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str | None) -> str | None:
        if v is not None and v not in _PROJECT_STATUSES:
            raise ValueError(f"status must be one of {sorted(_PROJECT_STATUSES)}.")
        return v

    @field_validator("deadline")
    @classmethod
    def deadline_must_be_future(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return v
        from datetime import timezone
        if v.tzinfo is None:
            raise ValueError("deadline must be timezone-aware.")
        if v <= datetime.now(tz=timezone.utc):
            raise ValueError("deadline must be a future date.")
        return v


class ProjectResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    user_id: str
    title: str
    description: str | None
    status: str
    deadline: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectListParams(BaseModel):
    """Query parameters for GET /projects."""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    status: str | None = Field(default=None)
    search: str | None = Field(default=None, max_length=255)
    sort_by: Literal["created_at", "updated_at", "deadline", "title"] = "created_at"
    sort_order: Literal["asc", "desc"] = "desc"
