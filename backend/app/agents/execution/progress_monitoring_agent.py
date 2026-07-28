"""
execution/progress_monitoring_agent.py

ProgressMonitoringAgent — Tier 3 Execution

Reads current project/task progress, detects overdue work,
computes completion percentages, and returns a structured summary.

Maps to AgentType.CONTEXT_RECOVERY (PROGRESS_MONITORING is already
registered by ProductivityPredictionAgent in the intelligence layer).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.execution.schemas import TaskProgressItem, ProgressMonitoringSummary
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a project progress monitoring expert. Analyze the following task data
and generate a concise progress summary with actionable insights.

Project: {project_title}
Total Tasks: {total_tasks}
Completed: {completed}
In Progress: {in_progress}
Blocked: {blocked}
Overdue: {overdue}
Overall Completion: {completion_pct:.1f}%

Task Details:
{tasks_json}

Recent Progress Logs:
{progress_logs_json}

Return a JSON object:
{{
  "insights": [
    "insight 1 — specific, actionable observation",
    "insight 2",
    "insight 3"
  ],
  "recommended_actions": ["action 1", "action 2"],
  "health_status": "on_track | at_risk | critical | completed"
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.CONTEXT_RECOVERY)
class ProgressMonitoringAgent(BaseAgent):
    """
    Monitors project/task progress, detects overdue work, computes
    completion percentages, and generates actionable insights.
    """

    agent_type = AgentType.CONTEXT_RECOVERY
    description = "Monitors task progress, detects overdue work, and generates progress insights."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        tasks: list[dict] = meta.get("tasks", [])
        progress_logs: list[dict] = meta.get("progress_logs", [])
        project_title: str = meta.get("project_title", "Unnamed Project")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks:
            try:
                from app.ai.tools.task_tool import GetTasksInput
                ti = GetTasksInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    limit=50,
                    project_id=context.project_id,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and isinstance(result.data, list):
                    tasks = result.data
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        if tool_registry and not progress_logs and context.task_id:
            try:
                from app.ai.tools.analytics_tool import GetProgressLogsInput
                ti = GetProgressLogsInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    task_id=context.task_id,
                    limit=20,
                )
                result = await tool_registry.execute("analytics.get_progress_logs", ti)
                if result.success and isinstance(result.data, list):
                    progress_logs = result.data
            except Exception:
                self._warn("Could not fetch progress logs from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        now_iso = datetime.now(tz=timezone.utc).isoformat()
        task_items: list[TaskProgressItem] = []
        for t in tasks:
            end_time = t.get("end_time") or t.get("deadline") or ""
            is_overdue = (
                bool(end_time)
                and end_time < now_iso
                and t.get("status") not in ("completed", "cancelled")
            )
            task_items.append(TaskProgressItem(
                task_id=str(t.get("id", "")),
                title=t.get("title", ""),
                status=t.get("status", "pending"),
                completion_percentage=float(t.get("completion_percentage", 0.0)),
                is_overdue=is_overdue,
                estimated_hours=float(t.get("estimated_hours") or 0.0),
                actual_hours=float(t.get("actual_hours") or 0.0),
            ))

        total = len(task_items)
        completed = sum(1 for t in task_items if t.status == "completed")
        in_progress = sum(1 for t in task_items if t.status == "in_progress")
        blocked = sum(1 for t in task_items if t.status == "blocked")
        overdue = sum(1 for t in task_items if t.is_overdue)
        completion_pct = round((completed / total * 100) if total else 0.0, 1)

        memory.remember_user(
            f"Monitor progress for project '{project_title}': "
            f"{completed}/{total} tasks completed."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "project_title": project_title,
                "total_tasks": total,
                "completed": completed,
                "in_progress": in_progress,
                "blocked": blocked,
                "overdue": overdue,
                "completion_pct": completion_pct,
                "tasks_json": json.dumps(
                    [{"title": t.title, "status": t.status, "is_overdue": t.is_overdue}
                     for t in task_items[:20]],
                    indent=2,
                ),
                "progress_logs_json": json.dumps(progress_logs[:10], indent=2, default=str),
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = raw.json_data if isinstance(raw.json_data, dict) else {}
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        insights: list[str] = safe_parse_list(parsed.get("insights", []))
        recommended_actions: list[str] = safe_parse_list(parsed.get("recommended_actions", []))
        health_status: str = parsed.get("health_status", "on_track")

        summary = ProgressMonitoringSummary(
            total_tasks=total,
            completed=completed,
            in_progress=in_progress,
            blocked=blocked,
            overdue=overdue,
            completion_percentage=completion_pct,
            task_items=task_items,
            insights=insights,
        )

        memory.remember_assistant(
            f"Progress: {completion_pct:.1f}% complete. "
            f"{overdue} overdue. Health: {health_status}."
        )
        await memory.store_long_term(
            content=build_memory_content("progress_monitoring", {
                "project": project_title,
                "completion_pct": completion_pct,
                "overdue": overdue,
                "health_status": health_status,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = summary.model_dump()
        data["task_items"] = [t.model_dump() for t in task_items]
        data["health_status"] = health_status
        data["recommended_actions"] = recommended_actions

        self._logger.info(
            "Progress monitored | pct=%.1f%% | overdue=%d | health=%s | user=%s",
            completion_pct, overdue, health_status, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Progress: {completion_pct:.1f}% complete "
                f"({completed}/{total} tasks). {overdue} overdue. "
                f"Health: {health_status}."
            ),
            data=data,
        )
