"""
communication/reflection_agent.py

ReflectionAgent — Tier 6 Reporting

Analyzes previous workflow executions, inspects workflow history,
identifies recurring failures and productivity patterns,
generates recommendations, and stores long-term memories.

Maps to AgentType.REFLECTION.
Uses the existing prompts/agent/reflection.txt template.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.utils import safe_parse_dict, safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput


@registry.register(AgentType.REFLECTION)
class ReflectionAgent(BaseAgent):
    """
    Analyzes workflow history and work sessions to identify patterns,
    recurring failures, and productivity trends. Generates actionable
    recommendations and stores insights in long-term memory.
    """

    agent_type = AgentType.REFLECTION
    description = "Analyzes workflow history, identifies patterns, and generates productivity recommendations."
    timeout = 120.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        user_name: str = meta.get("user_name", "User")
        period_start: str = meta.get("period_start", "last week")
        period_end: str = meta.get("period_end", "today")
        work_sessions: list[dict] = meta.get("work_sessions", [])
        tasks: list[dict] = meta.get("tasks", [])
        workflow_history: list[dict] = meta.get("workflow_history", [])
        patterns: str = meta.get("patterns", "No pattern data provided.")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not work_sessions:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    limit=30,
                )
                result = await tool_registry.execute("analytics.get_work_sessions", ti)
                if result.success and isinstance(result.data, list):
                    work_sessions = result.data
            except Exception:
                self._warn("Could not fetch work sessions from tool registry.")

        if tool_registry and not tasks:
            try:
                params: dict = {"limit": 50}
                if context.project_id:
                    params["project_id"] = context.project_id
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    **params,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and isinstance(result.data, list):
                    tasks = result.data
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        # ── Retrieve past reflections from long-term memory ───────────────────
        past_reflections = await memory.search_long_term(
            "reflection productivity patterns", top_k=5
        )
        past_context = (
            "\n".join(r.document.content for r in past_reflections)
            if past_reflections else "No previous reflections found."
        )

        # ── Compute stats ─────────────────────────────────────────────────────
        completed_tasks = [t for t in tasks if t.get("status") == "completed"]
        incomplete_tasks = [
            t for t in tasks
            if t.get("status") not in ("completed", "cancelled")
        ]

        total_sessions = len(work_sessions)
        session_durations = [
            float(s.get("duration_hours", s.get("duration_minutes", 0) / 60))
            for s in work_sessions
        ]
        total_hours = round(sum(session_durations), 2)
        avg_focus = round(
            sum(float(s.get("focus_score", 5)) for s in work_sessions) / total_sessions, 1
        ) if total_sessions else 0.0

        # Most productive day by session count
        day_counts: dict[str, int] = {}
        for s in work_sessions:
            day = str(s.get("date", s.get("started_at", "")))[:10]
            if day:
                day_counts[day] = day_counts.get(day, 0) + 1
        most_productive_day = max(day_counts, key=day_counts.get) if day_counts else "unknown"

        # Goals progress from workflow history
        goals_progress = json.dumps(
            [{"name": h.get("workflow_name", ""), "status": h.get("status", "")}
             for h in workflow_history[:10]],
            indent=2,
        ) if workflow_history else past_context

        # Detect recurring failures from workflow history
        failed_workflows = [
            h for h in workflow_history
            if h.get("status") in ("failed", "error")
        ]
        recurring_failures = list({h.get("workflow_name", "") for h in failed_workflows})

        memory.remember_user(
            f"Generate reflection for {period_start} to {period_end}."
        )

        variables = {
            "user_name": user_name,
            "period_start": period_start,
            "period_end": period_end,
            "completed_count": len(completed_tasks),
            "completed_tasks": json.dumps(
                [{"title": t.get("title", ""), "actual_hours": t.get("actual_hours", 0)}
                 for t in completed_tasks[:15]],
                indent=2,
            ),
            "incomplete_count": len(incomplete_tasks),
            "incomplete_tasks": json.dumps(
                [{"title": t.get("title", ""), "status": t.get("status", "")}
                 for t in incomplete_tasks[:10]],
                indent=2,
            ),
            "total_sessions": total_sessions,
            "total_hours": total_hours,
            "avg_focus_score": avg_focus,
            "most_productive_day": most_productive_day,
            "goals_progress": goals_progress,
            "patterns": (
                f"{patterns}\n\nRecurring failures: {recurring_failures}"
                if recurring_failures else patterns
            ),
        }

        try:
            raw = await llm.complete_agent(
                agent_name="reflection",
                variables=variables,
                expect_json=True,
            )
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        summary: str = parsed.get("summary", "")
        wins: list[str] = safe_parse_list(parsed.get("wins", []))
        challenges: list[str] = safe_parse_list(parsed.get("challenges", []))
        insights: list[str] = safe_parse_list(parsed.get("insights", []))
        next_focus: list[str] = safe_parse_list(parsed.get("next_period_focus", []))
        productivity_score: int = int(parsed.get("productivity_score", 5))
        momentum: str = parsed.get("momentum", "steady")
        encouragement: str = parsed.get("encouragement", "")
        positive_patterns: list[str] = safe_parse_list(
            parsed.get("patterns", {}).get("positive", [])
            if isinstance(parsed.get("patterns"), dict) else []
        )
        negative_patterns: list[str] = safe_parse_list(
            parsed.get("patterns", {}).get("negative", [])
            if isinstance(parsed.get("patterns"), dict) else []
        )

        memory.remember_assistant(
            f"Reflection complete. Score: {productivity_score}/10. "
            f"Momentum: {momentum}. {len(wins)} wins, {len(challenges)} challenges."
        )

        # ── Store rich long-term memory ───────────────────────────────────────
        await memory.store_long_term(
            content=build_memory_content("reflection", {
                "period": f"{period_start} to {period_end}",
                "productivity_score": productivity_score,
                "momentum": momentum,
                "wins": wins[:3],
                "insights": insights[:3],
                "next_focus": next_focus[:3],
                "recurring_failures": recurring_failures,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        # Store each insight individually for future semantic retrieval
        for insight in insights[:5]:
            await memory.store_long_term(
                content=f"[reflection_insight] {insight}",
                metadata={"user_id": context.user_id, "type": "insight"},
            )

        data = {
            "summary": summary,
            "wins": wins,
            "challenges": challenges,
            "patterns": {
                "positive": positive_patterns,
                "negative": negative_patterns,
            },
            "insights": insights,
            "next_period_focus": next_focus,
            "productivity_score": productivity_score,
            "momentum": momentum,
            "encouragement": encouragement,
            "period": {"start": period_start, "end": period_end},
            "stats": {
                "completed_tasks": len(completed_tasks),
                "total_sessions": total_sessions,
                "total_hours": total_hours,
                "avg_focus_score": avg_focus,
                "most_productive_day": most_productive_day,
                "recurring_failures": recurring_failures,
            },
        }

        self._logger.info(
            "Reflection generated | score=%d/10 | momentum=%s | wins=%d | user=%s",
            productivity_score, momentum, len(wins), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Reflection complete. Score: {productivity_score}/10. "
                f"Momentum: {momentum}. {len(wins)} wins identified."
            ),
            data=data,
        )
