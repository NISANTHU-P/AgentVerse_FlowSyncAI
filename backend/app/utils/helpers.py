import uuid
from datetime import datetime, timezone
from typing import Any


def generate_uuid() -> str:
    """Return a new UUID4 string."""
    return str(uuid.uuid4())


def utc_now() -> datetime:
    """Return the current UTC datetime (timezone-aware)."""
    return datetime.now(tz=timezone.utc)


def paginate(query_result: list[Any], page: int, page_size: int) -> dict[str, Any]:
    """
    Slice a list into a paginated response envelope.
    Pages are 1-indexed.
    """
    page = max(1, page)
    start = (page - 1) * page_size
    end = start + page_size
    items = query_result[start:end]
    return {
        "items": items,
        "total": len(query_result),
        "page": page,
        "page_size": page_size,
        "total_pages": max(1, -(-len(query_result) // page_size)),
    }


def sanitize_string(value: str) -> str:
    """Strip leading/trailing whitespace and collapse internal spaces."""
    return " ".join(value.split())
