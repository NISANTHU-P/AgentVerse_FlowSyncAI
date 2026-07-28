"""
schemas/common.py

Generic API response envelopes used by every router.
Enforces the consistent { success, message, data } contract
across the entire FlowSync API surface.
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    """
    Standard success response envelope.

    Usage:
        return APIResponse(success=True, message="Done.", data=user_response)
    """
    success: bool = True
    message: str
    data: T | None = None


class APIErrorResponse(BaseModel):
    """Standard error response envelope (mirrors exception handlers)."""
    success: bool = False
    error: str
    message: str


class MessageResponse(BaseModel):
    """Lightweight response for operations that return no data payload."""
    success: bool = True
    message: str
