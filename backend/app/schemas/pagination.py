"""
schemas/pagination.py

Generic paginated response envelope used by all list endpoints.
"""

from __future__ import annotations

from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """
    Wraps any list endpoint response with pagination metadata.

    items       — The current page of results
    total       — Total number of matching records
    page        — Current page number (1-indexed)
    page_size   — Number of items per page
    total_pages — Total number of pages
    """
    success: bool = True
    message: str
    items: list[T]
    total: int
    page: int
    page_size: int
    total_pages: int
