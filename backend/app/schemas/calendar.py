"""
schemas/calendar.py

Pydantic v2 schemas for CalendarEvent request/response contracts.
Supports one-time and recurring events.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator, model_validator

_EVENT_TYPES = {
    "meeting", "personal", "deadline", "focus_time",
    "break", "task_block", "class", "work_block",
}
_RECURRENCE_RULES = {"none", "daily", "weekly", "monthly"}


class CalendarEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255, examples=["Team Standup"])
    event_start: datetime = Field(..., examples=["2025-08-01T10:00:00Z"])
    event_end: datetime = Field(..., examples=["2025-08-01T10:30:00Z"])
    event_type: str = Field(..., examples=["meeting"])
    recurrence: str = Field(default="none", examples=["weekly"])

    @field_validator("event_start", "event_end")
    @classmethod
    def must_be_aware(cls, v: datetime) -> datetime:
        if v.tzinfo is None:
            raise ValueError("Datetime must be timezone-aware.")
        return v

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, v: str) -> str:
        if v not in _EVENT_TYPES:
            raise ValueError(f"event_type must be one of {sorted(_EVENT_TYPES)}.")
        return v

    @field_validator("recurrence")
    @classmethod
    def validate_recurrence(cls, v: str) -> str:
        if v not in _RECURRENCE_RULES:
            raise ValueError(f"recurrence must be one of {sorted(_RECURRENCE_RULES)}.")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> CalendarEventCreate:
        if self.event_end <= self.event_start:
            raise ValueError("event_end must be after event_start.")
        return self


class CalendarEventUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    event_start: datetime | None = Field(default=None)
    event_end: datetime | None = Field(default=None)
    event_type: str | None = Field(default=None)
    recurrence: str | None = Field(default=None)

    @field_validator("event_start", "event_end")
    @classmethod
    def must_be_aware(cls, v: datetime | None) -> datetime | None:
        if v is not None and v.tzinfo is None:
            raise ValueError("Datetime must be timezone-aware.")
        return v

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _EVENT_TYPES:
            raise ValueError(f"event_type must be one of {sorted(_EVENT_TYPES)}.")
        return v

    @field_validator("recurrence")
    @classmethod
    def validate_recurrence(cls, v: str | None) -> str | None:
        if v is not None and v not in _RECURRENCE_RULES:
            raise ValueError(f"recurrence must be one of {sorted(_RECURRENCE_RULES)}.")
        return v

    @model_validator(mode="after")
    def end_after_start(self) -> CalendarEventUpdate:
        if (
            self.event_start is not None
            and self.event_end is not None
            and self.event_end <= self.event_start
        ):
            raise ValueError("event_end must be after event_start.")
        return self


class CalendarEventResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    user_id: str
    title: str
    event_start: datetime
    event_end: datetime
    event_type: str
    recurrence: str


class CalendarListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)
    event_type: str | None = Field(default=None)
    from_date: datetime | None = Field(default=None)
    to_date: datetime | None = Field(default=None)
    sort_order: Literal["asc", "desc"] = "asc"


class CalendarConflict(BaseModel):
    """Describes a detected calendar conflict."""
    event_id: str
    event_title: str
    overlap_start: datetime
    overlap_end: datetime
