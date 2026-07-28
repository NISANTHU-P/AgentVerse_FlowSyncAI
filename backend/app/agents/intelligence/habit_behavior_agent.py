"""
intelligence/habit_behavior_agent.py

HabitBehaviorAgent — Tier 5 Learning

Analyzes work session history to identify behavioral patterns:
  - peak productivity windows
  - recurring procrastination signals
  - habit streaks and consistency
  - behavioral recommendations

Maps to AgentType.HABIT_BEHAVIOR.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput

_PROMPT = """\
You are a behavioral analytics expert. Analyze the following work session
history to identify habits, patterns, and behavioral trends.

Work Sessions ({session_count} sessions):
{sessions_summary}

Task Completion Patterns:
- Total tasks: {total_tasks}
- Completed: {completed_tasks}
- Average completion rate: {completion_rate:.1f}%

Active Days (last 14 days): {active_days}
Most Active Hour (if known): {peak_hour}

Return a JSON object:
{{
  "peak_productivity_window": "e.g. 9am-11am",
  "consistency_score": <float 0-100>,
  "habit_streaks": [
    {{
      "habit": "description of the habit",
      "streak_days": <int>,
      "is_positive": <bool>
    }}
  ],
  "procrastination_signals": ["signal 1", "signal 2"],
  "behavioral_recommendations": ["recommendation 1", "recommendation 2", "recommendation 3"],
  "focus_pattern": "morning | afternoon | evening | inconsistent",
  "summary": "2-3 sentence behavioral summary"
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.HABIT_BEHAVIOR)
class HabitBehaviorAgent(BaseAgent):
    """
    Analyzes work session history to identify behavioral patterns,
    habit streaks, procrastination signals, and peak productivity windows.
    """

    agent_type = AgentType.HABIT_BEHAVIOR
    description = "Identifies behavioral patterns, habit streaks, and productivity windows from work history."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        sessions: list[dict] = meta.get("work_sessions", [])
        tasks: list[dict] = meta.get("tasks", [])

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not sessions:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    limit=50,
                )
                result = await tool_registry.execute("analytics.get_work_sessions", ti)
                if result.success and isinstance(result.data, list):
                    sessions = result.data
            except Exception:
                self._warn("Could not fetch work sessions from tool registry.")

        if tool_registry and not tasks:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    limit=50,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and isinstance(result.data, list):
                    tasks = result.data
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        completion_rate = (completed_tasks / total_tasks * 100) if total_tasks else 0.0

        active_days = len({
            str(s.get("date", s.get("started_at", "")))[:10]
            for s in sessions
            if s.get("date") or s.get("started_at")
        })

        # Detect peak hour from session start times
        hour_counts: dict[int, int] = {}
        for s in sessions:
            started = str(s.get("started_at", ""))
            if "T" in started:
                try:
                    hour = int(started[11:13])
                    hour_counts[hour] = hour_counts.get(hour, 0) + 1
                except (ValueError, IndexError):
                    pass
        peak_hour = (
            f"{max(hour_counts, key=hour_counts.get):02d}:00"
            if hour_counts else "unknown"
        )

        memory.remember_user("Analyze behavioral patterns from work history.")

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "session_count": len(sessions),
                "sessions_summary": json.dumps(sessions[:15], indent=2, default=str),
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "completion_rate": completion_rate,
                "active_days": active_days,
                "peak_hour": peak_hour,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        data = {
            "peak_productivity_window": parsed.get("peak_productivity_window", "unknown"),
            "consistency_score": float(parsed.get("consistency_score", 0.0)),
            "habit_streaks": parsed.get("habit_streaks", []),
            "procrastination_signals": parsed.get("procrastination_signals", []),
            "behavioral_recommendations": parsed.get("behavioral_recommendations", []),
            "focus_pattern": parsed.get("focus_pattern", "inconsistent"),
            "summary": parsed.get("summary", ""),
            "stats": {
                "session_count": len(sessions),
                "active_days": active_days,
                "peak_hour": peak_hour,
                "completion_rate": round(completion_rate, 1),
            },
        }

        memory.remember_assistant(
            f"Behavioral analysis: {data['focus_pattern']} focus pattern. "
            f"Consistency: {data['consistency_score']:.0f}/100."
        )
        await memory.store_long_term(
            content=build_memory_content("habit_behavior", {
                "focus_pattern": data["focus_pattern"],
                "consistency_score": data["consistency_score"],
                "peak_window": data["peak_productivity_window"],
            }),
            metadata={"user_id": context.user_id},
        )

        self._logger.info(
            "Habits analyzed | pattern=%s | consistency=%.0f | user=%s",
            data["focus_pattern"], data["consistency_score"], context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Behavioral analysis complete. Focus pattern: {data['focus_pattern']}. "
                f"Consistency score: {data['consistency_score']:.0f}/100."
            ),
            data=data,
        )
