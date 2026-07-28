"""
intelligence/productivity_prediction_agent.py

ProductivityPredictionAgent — Tier 4 Intelligence

Analyzes work sessions, progress logs, calendar, and history to predict:
  - daily/weekly productivity
  - completion probability
  - burnout probability

Maps to AgentType.PROGRESS_MONITORING (Tier 4 Intelligence).
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.intelligence.schemas import ProductivityPrediction
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput

_PROMPT = """\
You are a productivity analytics expert. Analyze the following work history
and predict future productivity patterns.

Work Sessions (last {session_count} sessions):
{sessions_summary}

Progress Data:
- Tasks completed this week: {completed_this_week}
- Tasks in progress: {in_progress_count}
- Average session duration (hours): {avg_session_hours}
- Total hours logged this week: {total_hours_week}

Calendar Load:
{calendar_summary}

Historical Patterns:
{history_notes}

Return a JSON object:
{{
  "predicted_daily_hours": <float — expected productive hours per day>,
  "predicted_weekly_hours": <float — expected productive hours this week>,
  "completion_probability": <float 0.0-1.0 — probability current tasks complete on time>,
  "burnout_probability": <float 0.0-1.0 — probability of burnout in next 2 weeks>,
  "confidence": <float 0.0-1.0>,
  "trend": "improving | steady | declining",
  "recommendations": ["actionable recommendation 1", "actionable recommendation 2"],
  "reasoning": "brief explanation of the prediction"
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.PROGRESS_MONITORING)
class ProductivityPredictionAgent(BaseAgent):
    """
    Predicts future productivity, completion probability, and burnout risk
    by analyzing work session history and progress logs.
    """

    agent_type = AgentType.PROGRESS_MONITORING
    description = "Predicts productivity, completion probability, and burnout risk."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        sessions: list[dict] = meta.get("work_sessions", [])
        tasks: list[dict] = meta.get("tasks", [])
        calendar_events: list[dict] = meta.get("calendar_events", [])
        history_notes: str = meta.get("history_notes", "No historical data available.")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry if available ────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not sessions:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters={"limit": 20},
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
                    parameters={"limit": 30},
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and result.data:
                    tasks = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        completed_this_week = sum(1 for t in tasks if t.get("status") == "completed")
        in_progress_count = sum(1 for t in tasks if t.get("status") == "in_progress")
        session_durations = [
            float(s.get("duration_hours", s.get("duration_minutes", 0) / 60))
            for s in sessions
        ]
        avg_session_hours = (
            round(sum(session_durations) / len(session_durations), 2)
            if session_durations else 0.0
        )
        total_hours_week = round(sum(session_durations), 2)

        import json
        sessions_summary = json.dumps(sessions[:10], indent=2, default=str)
        calendar_summary = json.dumps(calendar_events[:5], indent=2, default=str)

        memory.remember_user("Predict productivity based on work history.")

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "session_count": len(sessions),
                "sessions_summary": sessions_summary,
                "completed_this_week": completed_this_week,
                "in_progress_count": in_progress_count,
                "avg_session_hours": avg_session_hours,
                "total_hours_week": total_hours_week,
                "calendar_summary": calendar_summary,
                "history_notes": history_notes,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        prediction = ProductivityPrediction(
            predicted_daily_hours=float(parsed.get("predicted_daily_hours", 0.0)),
            predicted_weekly_hours=float(parsed.get("predicted_weekly_hours", 0.0)),
            completion_probability=float(parsed.get("completion_probability", 0.5)),
            burnout_probability=float(parsed.get("burnout_probability", 0.2)),
            confidence=float(parsed.get("confidence", 0.8)),
            trend=parsed.get("trend", "steady"),
            recommendations=parsed.get("recommendations", []),
            reasoning=parsed.get("reasoning", ""),
        )

        memory.remember_assistant(
            f"Predicted {prediction.predicted_weekly_hours}h/week. "
            f"Completion: {prediction.completion_probability:.0%}. "
            f"Burnout risk: {prediction.burnout_probability:.0%}."
        )
        await memory.store_long_term(
            content=build_memory_content("productivity_prediction", {
                "weekly_hours": prediction.predicted_weekly_hours,
                "completion_prob": prediction.completion_probability,
                "trend": prediction.trend,
            }),
            metadata={"user_id": context.user_id},
        )

        self._logger.info(
            "Productivity predicted | trend=%s | completion=%.0f%% | burnout=%.0f%% | user=%s",
            prediction.trend,
            prediction.completion_probability * 100,
            prediction.burnout_probability * 100,
            context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Productivity trend: {prediction.trend}. "
                f"Completion probability: {prediction.completion_probability:.0%}."
            ),
            data=prediction.model_dump(),
        )
