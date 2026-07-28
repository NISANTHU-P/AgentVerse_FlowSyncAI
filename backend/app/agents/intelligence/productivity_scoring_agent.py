"""
intelligence/productivity_scoring_agent.py

ProductivityScoringAgent — Tier 4 Intelligence

Calculates:
  - focus score, completion score, consistency score,
    schedule adherence, overall productivity score.

Maps to AgentType.PRODUCTIVITY_ANALYTICS.
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.intelligence.schemas import ProductivityScore
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput

_PROMPT = """\
You are a productivity scoring expert. Calculate detailed productivity scores
for the following user data.

Work Sessions ({session_count} sessions):
{sessions_summary}

Task Completion Data:
- Total tasks: {total_tasks}
- Completed: {completed_tasks}
- On-time completions: {on_time_completions}
- Overdue tasks: {overdue_tasks}

Schedule Adherence:
- Scheduled blocks: {scheduled_blocks}
- Blocks completed on time: {blocks_on_time}

Focus Data:
- Average session length (hours): {avg_session_hours}
- Sessions with no interruptions: {focused_sessions}

Consistency (days active in last 14 days): {active_days}

Calculate and return a JSON object:
{{
  "focus_score": <float 0-100>,
  "completion_score": <float 0-100>,
  "consistency_score": <float 0-100>,
  "schedule_adherence_score": <float 0-100>,
  "overall_score": <float 0-100>,
  "grade": "A | B | C | D | F",
  "improvement_suggestions": ["suggestion 1", "suggestion 2", "suggestion 3"],
  "strengths": ["strength 1", "strength 2"]
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.PRODUCTIVITY_ANALYTICS)
class ProductivityScoringAgent(BaseAgent):
    """
    Scores user productivity across focus, completion, consistency,
    and schedule adherence dimensions.
    """

    agent_type = AgentType.PRODUCTIVITY_ANALYTICS
    description = "Calculates multi-dimensional productivity scores with improvement suggestions."
    timeout = 60.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        sessions: list[dict] = meta.get("work_sessions", [])
        tasks: list[dict] = meta.get("tasks", [])
        schedules: list[dict] = meta.get("schedules", [])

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
                    parameters={"limit": 30},
                )
                result = await tool_registry.execute("analytics.get_work_sessions", ti)
                if result.success and result.data:
                    sessions = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch work sessions from tool registry.")

        if tool_registry and not tasks:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters={"limit": 50},
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and result.data:
                    tasks = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        total_tasks = len(tasks)
        completed_tasks = sum(1 for t in tasks if t.get("status") == "completed")
        overdue_tasks = sum(1 for t in tasks if t.get("is_overdue") or t.get("overdue"))
        on_time = completed_tasks - overdue_tasks if completed_tasks > overdue_tasks else 0

        durations = [
            float(s.get("duration_hours", s.get("duration_minutes", 0) / 60))
            for s in sessions
        ]
        avg_session_hours = round(sum(durations) / len(durations), 2) if durations else 0.0
        focused_sessions = sum(
            1 for s in sessions
            if float(s.get("duration_hours", s.get("duration_minutes", 0) / 60)) >= 1.0
        )

        scheduled_blocks = len(schedules)
        blocks_on_time = sum(1 for s in schedules if s.get("status") == "completed")

        active_days = len({
            str(s.get("date", s.get("started_at", "")))[:10]
            for s in sessions
            if s.get("date") or s.get("started_at")
        })

        import json
        sessions_summary = json.dumps(sessions[:10], indent=2, default=str)

        memory.remember_user("Calculate productivity scores.")

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "session_count": len(sessions),
                "sessions_summary": sessions_summary,
                "total_tasks": total_tasks,
                "completed_tasks": completed_tasks,
                "on_time_completions": on_time,
                "overdue_tasks": overdue_tasks,
                "scheduled_blocks": scheduled_blocks,
                "blocks_on_time": blocks_on_time,
                "avg_session_hours": avg_session_hours,
                "focused_sessions": focused_sessions,
                "active_days": active_days,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        score = ProductivityScore(
            focus_score=float(parsed.get("focus_score", 0.0)),
            completion_score=float(parsed.get("completion_score", 0.0)),
            consistency_score=float(parsed.get("consistency_score", 0.0)),
            schedule_adherence_score=float(parsed.get("schedule_adherence_score", 0.0)),
            overall_score=float(parsed.get("overall_score", 0.0)),
            grade=parsed.get("grade", "C"),
            improvement_suggestions=parsed.get("improvement_suggestions", []),
            strengths=parsed.get("strengths", []),
        )

        memory.remember_assistant(
            f"Productivity score: {score.overall_score:.1f}/100 (Grade {score.grade})."
        )
        await memory.store_long_term(
            content=build_memory_content("productivity_scoring", {
                "overall_score": score.overall_score,
                "grade": score.grade,
            }),
            metadata={"user_id": context.user_id},
        )

        self._logger.info(
            "Productivity scored | overall=%.1f | grade=%s | user=%s",
            score.overall_score, score.grade, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Productivity score: {score.overall_score:.1f}/100 (Grade {score.grade}).",
            data=score.model_dump(),
        )
