"""
intelligence/time_estimation_agent.py

TimeEstimationAgent — Tier 2 Scheduling / Tier 4 Intelligence

Estimates:
  - remaining work per task
  - goal completion date
  - project completion date

Uses existing task, schedule, and progress repositories via tool registry.
Maps to AgentType.TIME_ESTIMATION.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.intelligence.schemas import TaskTimeEstimate, TimeEstimationResult
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput

_PROMPT = """\
You are a time estimation expert. Given the following task data, progress,
and schedule history, estimate remaining work and completion dates.

Tasks ({task_count} total):
{tasks_summary}

Progress Data:
{progress_summary}

Schedule History:
{schedule_summary}

Velocity (average hours completed per day): {velocity}
Available hours per day: {available_hours_per_day}
Today's date: {today}

For each incomplete task, estimate remaining work. Then return a JSON object:
{{
  "task_estimates": [
    {{
      "task_title": "task title",
      "remaining_hours": <float>,
      "estimated_completion_date": "YYYY-MM-DD",
      "confidence": <float 0.0-1.0>,
      "notes": "any estimation notes"
    }}
  ],
  "total_remaining_hours": <float>,
  "goal_completion_date": "YYYY-MM-DD or empty string",
  "project_completion_date": "YYYY-MM-DD or empty string",
  "confidence": <float 0.0-1.0>,
  "assumptions": ["assumption 1", "assumption 2"]
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.TIME_ESTIMATION)
class TimeEstimationAgent(BaseAgent):
    """
    Estimates remaining work and completion dates for tasks, goals,
    and projects using actual progress data and velocity.
    """

    agent_type = AgentType.TIME_ESTIMATION
    description = "Estimates remaining work and completion dates using progress and schedule data."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        from datetime import date

        meta = context.metadata
        tasks: list[dict] = meta.get("tasks", [])
        progress_data: list[dict] = meta.get("progress_data", [])
        schedules: list[dict] = meta.get("schedules", [])
        available_hours_per_day: float = float(meta.get("available_hours_per_day", 6.0))
        today: str = meta.get("today", str(date.today()))

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks:
            try:
                params: dict = {"limit": 50}
                if context.project_id:
                    params["project_id"] = context.project_id
                if context.goal_id:
                    params["goal_id"] = context.goal_id
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters=params,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and result.data:
                    tasks = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        if tool_registry and not progress_data and context.task_id:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters={"task_id": context.task_id, "limit": 20},
                )
                result = await tool_registry.execute("analytics.get_progress_logs", ti)
                if result.success and result.data:
                    progress_data = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch progress logs from tool registry.")

        # ── Compute velocity ──────────────────────────────────────────────────
        completed_hours = sum(
            float(t.get("actual_hours", t.get("estimated_hours", 0)))
            for t in tasks
            if t.get("status") == "completed"
        )
        active_days = max(len({
            str(p.get("logged_at", ""))[:10]
            for p in progress_data
            if p.get("logged_at")
        }), 1)
        velocity = round(completed_hours / active_days, 2) if completed_hours else available_hours_per_day

        incomplete_tasks = [t for t in tasks if t.get("status") not in ("completed", "cancelled")]

        tasks_summary = json.dumps(
            [
                {
                    "title": t.get("title", ""),
                    "status": t.get("status", ""),
                    "estimated_hours": t.get("estimated_hours", 0),
                    "actual_hours": t.get("actual_hours", 0),
                    "priority": t.get("priority", "medium"),
                }
                for t in incomplete_tasks[:20]
            ],
            indent=2,
        )
        progress_summary = json.dumps(progress_data[:10], indent=2, default=str)
        schedule_summary = json.dumps(schedules[:10], indent=2, default=str)

        memory.remember_user(f"Estimate completion time for {len(incomplete_tasks)} tasks.")

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "task_count": len(incomplete_tasks),
                "tasks_summary": tasks_summary,
                "progress_summary": progress_summary,
                "schedule_summary": schedule_summary,
                "velocity": velocity,
                "available_hours_per_day": available_hours_per_day,
                "today": today,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        raw_estimates = parsed.get("task_estimates", [])
        task_estimates: list[TaskTimeEstimate] = []
        for item in raw_estimates:
            if not isinstance(item, dict):
                continue
            task_estimates.append(TaskTimeEstimate(
                task_title=item.get("task_title", ""),
                remaining_hours=float(item.get("remaining_hours", 0.0)),
                estimated_completion_date=item.get("estimated_completion_date", ""),
                confidence=float(item.get("confidence", 0.8)),
                notes=item.get("notes", ""),
            ))

        result_obj = TimeEstimationResult(
            task_estimates=task_estimates,
            total_remaining_hours=float(parsed.get("total_remaining_hours", 0.0)),
            goal_completion_date=parsed.get("goal_completion_date", ""),
            project_completion_date=parsed.get("project_completion_date", ""),
            confidence=float(parsed.get("confidence", 0.8)),
            assumptions=parsed.get("assumptions", []),
        )

        memory.remember_assistant(
            f"Estimated {len(task_estimates)} tasks. "
            f"Total remaining: {result_obj.total_remaining_hours:.1f}h. "
            f"Project completion: {result_obj.project_completion_date}."
        )
        await memory.store_long_term(
            content=build_memory_content("time_estimation", {
                "total_remaining_hours": result_obj.total_remaining_hours,
                "project_completion_date": result_obj.project_completion_date,
                "task_count": len(task_estimates),
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = result_obj.model_dump()
        data["task_estimates"] = [e.model_dump() for e in task_estimates]
        data["velocity_hours_per_day"] = velocity

        self._logger.info(
            "Time estimated | tasks=%d | remaining=%.1fh | completion=%s | user=%s",
            len(task_estimates),
            result_obj.total_remaining_hours,
            result_obj.project_completion_date,
            context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Estimated {len(task_estimates)} tasks. "
                f"{result_obj.total_remaining_hours:.1f}h remaining. "
                f"Project completion: {result_obj.project_completion_date or 'TBD'}."
            ),
            data=data,
        )
