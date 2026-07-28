"""
shared/utils.py

Common parsing helpers shared across planning agents.
"""

from __future__ import annotations

import json
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)


def safe_parse_list(data: Any, fallback: list | None = None) -> list:
    """Return data if it's a list, else fallback."""
    if isinstance(data, list):
        return data
    logger.warning("Expected list, got %s — using fallback.", type(data).__name__)
    return fallback or []


def safe_parse_dict(data: Any, fallback: dict | None = None) -> dict:
    """Return data if it's a dict, else fallback."""
    if isinstance(data, dict):
        return data
    logger.warning("Expected dict, got %s — using fallback.", type(data).__name__)
    return fallback or {}


def extract_json_field(data: dict, key: str, default: Any = None) -> Any:
    """Safely extract a field from a parsed JSON dict."""
    return data.get(key, default)


def tasks_to_summary_list(tasks: list[dict]) -> list[dict]:
    """Reduce task dicts to title + estimated_hours for prompt injection."""
    return [
        {
            "title": t.get("title", ""),
            "estimated_hours": t.get("estimated_hours", 0),
            "priority": t.get("priority", "medium"),
            "depends_on_titles": t.get("depends_on_titles", []),
        }
        for t in tasks
    ]


def sum_estimated_hours(tasks: list[dict]) -> float:
    """Sum estimated_hours across a task list."""
    return sum(float(t.get("estimated_hours", 0)) for t in tasks)


def build_memory_content(agent_name: str, summary: dict) -> str:
    """Serialize agent output summary for long-term memory storage."""
    return f"[{agent_name}] {json.dumps(summary, default=str)}"
