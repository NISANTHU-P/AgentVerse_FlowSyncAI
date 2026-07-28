"""
shared/prompts.py

Prompt helper functions shared across planning agents.
Builds variable dicts for LLMService.complete_agent() calls.
"""

from __future__ import annotations

import json
from typing import Any


def goal_understanding_vars(
    user_goal: str,
    active_projects: list[dict] | None = None,
    current_workload: str = "moderate",
    deadline_pressure: str = "normal",
) -> dict[str, Any]:
    return {
        "user_goal": user_goal,
        "active_projects": json.dumps(active_projects or [], indent=2),
        "current_workload": current_workload,
        "deadline_pressure": deadline_pressure,
    }


def task_decomposition_vars(
    goal_title: str,
    goal_description: str,
    success_criteria: list[str],
    estimated_duration_days: int,
    priority: str,
    deadline: str,
    existing_tasks: list[dict] | None = None,
) -> dict[str, Any]:
    return {
        "goal_title": goal_title,
        "goal_description": goal_description,
        "success_criteria": "\n".join(f"- {c}" for c in success_criteria),
        "estimated_duration_days": estimated_duration_days,
        "priority": priority,
        "deadline": deadline or "not set",
        "existing_tasks": json.dumps(existing_tasks or [], indent=2),
    }


def dependency_analysis_vars(tasks: list[dict]) -> dict[str, Any]:
    return {"task_list": json.dumps(tasks, indent=2)}


def scheduling_vars(
    tasks: list[dict],
    availability_windows: str = "9am-6pm weekdays",
    calendar_events: list[dict] | None = None,
    preferred_hours: str = "9am-5pm",
    focus_session_minutes: int = 90,
    break_minutes: int = 15,
    peak_time: str = "morning",
    max_daily_hours: int = 8,
) -> dict[str, Any]:
    return {
        "task_list": json.dumps(tasks, indent=2),
        "availability_windows": availability_windows,
        "calendar_events": json.dumps(calendar_events or [], indent=2),
        "preferred_hours": preferred_hours,
        "focus_session_minutes": focus_session_minutes,
        "break_minutes": break_minutes,
        "peak_time": peak_time,
        "max_daily_hours": max_daily_hours,
    }


def priority_optimization_vars(
    tasks: list[dict],
    deadline: str = "not set",
    context: str = "",
) -> dict[str, Any]:
    return {
        "task_list": json.dumps(tasks, indent=2),
        "deadline": deadline,
        "context": context,
    }


def resource_allocation_vars(
    tasks: list[dict],
    available_hours_per_day: float = 8.0,
    context: str = "",
) -> dict[str, Any]:
    return {
        "task_list": json.dumps(tasks, indent=2),
        "available_hours_per_day": available_hours_per_day,
        "context": context,
    }
