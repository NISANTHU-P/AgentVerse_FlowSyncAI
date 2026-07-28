"""
schemas/notification.py

Pydantic v2 schemas for Notification request/response contracts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field, field_validator

_NOTIFICATION_TYPES = {
    "reminder", "deadline_warning", "risk_alert",
    "progress_update", "schedule_change", "agent_insight",
    "meeting", "system",
}


class NotificationCreate(BaseModel):
    """
    Internal schema used by services and agents to create notifications.
    Not exposed as a public API endpoint — notifications are system-generated.
    """
    user_id: str = Field(..., min_length=36, max_length=36)
    title: str = Field(..., min_length=1, max_length=255)
    message: str = Field(..., min_length=1)
    notification_type: str = Field(..., examples=["reminder"])

    @field_validator("notification_type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        if v not in _NOTIFICATION_TYPES:
            raise ValueError(f"notification_type must be one of {sorted(_NOTIFICATION_TYPES)}.")
        return v


class NotificationResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: str
    user_id: str
    title: str
    message: str
    notification_type: str
    is_read: bool
    created_at: datetime


class NotificationListParams(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    is_read: bool | None = Field(default=None)
    notification_type: str | None = Field(default=None)
    sort_order: Literal["asc", "desc"] = "desc"


class NotificationSummary(BaseModel):
    """Unread count summary for the notification bell icon."""
    total: int
    unread: int
