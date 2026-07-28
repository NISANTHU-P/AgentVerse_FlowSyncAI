"""
schemas/work_session.py

Pydantic v2 schemas for WorkSession request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class WorkSessionStart(BaseModel):
    """Request body for POST /work-session/start."""
    task_id: str = Field(..., min_length=36, max_length=36)


class WorkSessionEnd(BaseModel):
    """
    Request body for POST /work-session/end.
    focus_score and interruptions are self-reported by the client.
    The Focus Management Agent will later enrich these values.
    """
    focus_score: float | None = Field(
        default=None,
        ge=0.0,
        le=10.0,
        description="Self-reported focus quality (0.0–10.0)",
        examples=[7.5],
    )
    interruptions: int = Field(
        default=0,
        ge=0,
        description="Number of interruptions during the session",
        examples=[2],
    )
    notes: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional session notes",
    )


class WorkSessionResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    user_id: str
    task_id: str
    start_time: datetime
    end_time: datetime | None
    focus_score: float | None
    interruptions: int
    duration_minutes: float | None = None   # Computed field, not stored


class WorkSessionHistoryParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    task_id: str | None = Field(default=None)
    from_date: datetime | None = Field(default=None)
    to_date: datetime | None = Field(default=None)
    sort_order: Literal["asc", "desc"] = "desc"
