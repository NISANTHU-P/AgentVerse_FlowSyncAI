"""
execution/notification_reminder_agent.py

NotificationReminderAgent — Tier 3 Execution

Builds reminder notifications, escalates overdue tasks,
generates daily summaries, and sends deadline alerts.

Maps to AgentType.NOTIFICATION_REMINDER.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.execution.schemas import NotificationItem, NotificationBatch
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a smart notification system. Generate targeted, actionable notifications
for the following user context.

User Context:
- Overdue tasks: {overdue_count}
- Tasks due today: {due_today_count}
- Tasks due this week: {due_week_count}
- Blocked tasks: {blocked_count}
- Project health: {health_status}

Overdue Tasks:
{overdue_tasks_json}

Tasks Due Today:
{due_today_json}

Recent Activity:
{recent_activity}

Generate a JSON array of notifications (max 5, prioritized by urgency):
[
  {{
    "title": "short notification title (max 60 chars)",
    "message": "clear, actionable message (max 200 chars)",
    "notification_type": "reminder | deadline_warning | risk_alert | daily_summary",
    "priority": "low | normal | high | urgent",
    "related_task_id": "task id if applicable, else empty string",
    "related_project_id": "project id if applicable, else empty string"
  }}
]

Return only the JSON array. No explanation.
"""


@registry.register(AgentType.NOTIFICATION_REMINDER)
class NotificationReminderAgent(BaseAgent):
    """
    Generates and sends targeted notifications: reminders, deadline alerts,
    overdue escalations, and daily summaries.
    """

    agent_type = AgentType.NOTIFICATION_REMINDER
    description = "Generates and sends reminders, deadline alerts, and daily summaries."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        tasks: list[dict] = meta.get("tasks", [])
        health_status: str = meta.get("health_status", "on_track")
        recent_activity: str = meta.get("recent_activity", "No recent activity data.")
        send_notifications: bool = meta.get("send_notifications", False)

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

        # ── Classify tasks ────────────────────────────────────────────────────
        from datetime import date, timezone, datetime as dt
        today_str = date.today().isoformat()
        week_end = date.today().toordinal() + 7

        overdue_tasks = [
            t for t in tasks
            if t.get("end_time", t.get("deadline", "")) < today_str
            and t.get("status") not in ("completed", "cancelled")
            and t.get("end_time", t.get("deadline", ""))
        ]
        due_today = [
            t for t in tasks
            if str(t.get("end_time", t.get("deadline", "")))[:10] == today_str
            and t.get("status") not in ("completed", "cancelled")
        ]
        due_week = [
            t for t in tasks
            if t.get("end_time", t.get("deadline", ""))
            and date.fromisoformat(str(t.get("end_time", t.get("deadline", "")))[:10]).toordinal() <= week_end
            and t.get("status") not in ("completed", "cancelled")
        ]
        blocked = [t for t in tasks if t.get("status") == "blocked"]

        memory.remember_user(
            f"Generate notifications: {len(overdue_tasks)} overdue, "
            f"{len(due_today)} due today."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "overdue_count": len(overdue_tasks),
                "due_today_count": len(due_today),
                "due_week_count": len(due_week),
                "blocked_count": len(blocked),
                "health_status": health_status,
                "overdue_tasks_json": json.dumps(
                    [{"id": str(t.get("id", "")), "title": t.get("title", ""), "deadline": str(t.get("end_time", t.get("deadline", "")))}
                     for t in overdue_tasks[:5]],
                    indent=2,
                ),
                "due_today_json": json.dumps(
                    [{"id": str(t.get("id", "")), "title": t.get("title", "")}
                     for t in due_today[:5]],
                    indent=2,
                ),
                "recent_activity": recent_activity,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        notifications: list[NotificationItem] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            notifications.append(NotificationItem(
                title=item.get("title", "")[:200],
                message=item.get("message", "")[:500],
                notification_type=item.get("notification_type", "reminder"),
                priority=item.get("priority", "normal"),
                related_task_id=item.get("related_task_id", ""),
                related_project_id=item.get("related_project_id", ""),
            ))

        # ── Optionally send via tool registry ─────────────────────────────────
        sent_count = 0
        if send_notifications and tool_registry:
            for notif in notifications:
                try:
                    from app.ai.tools.notification_tool import SendNotificationInput
                    ti = SendNotificationInput(
                        user_id=context.user_id,
                        request_id=context.request_id,
                        title=notif.title,
                        message=notif.message,
                        notification_type=notif.notification_type,
                        priority=notif.priority,
                        related_task_id=notif.related_task_id or None,
                        related_project_id=notif.related_project_id or None,
                    )
                    result = await tool_registry.execute("notification.send", ti)
                    if result.success:
                        sent_count += 1
                except Exception:
                    self._warn(f"Could not send notification: {notif.title}")

        batch = NotificationBatch(
            notifications=notifications,
            sent_count=sent_count,
            skipped_count=len(notifications) - sent_count,
            summary=(
                f"Generated {len(notifications)} notifications "
                f"({len(overdue_tasks)} overdue, {len(due_today)} due today)."
            ),
        )

        memory.remember_assistant(
            f"Generated {len(notifications)} notifications. Sent: {sent_count}."
        )
        await memory.store_long_term(
            content=build_memory_content("notification_reminder", {
                "notification_count": len(notifications),
                "overdue_count": len(overdue_tasks),
                "sent_count": sent_count,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = batch.model_dump()
        data["notifications"] = [n.model_dump() for n in notifications]
        data["overdue_task_count"] = len(overdue_tasks)
        data["due_today_count"] = len(due_today)

        self._logger.info(
            "Notifications generated | count=%d | sent=%d | overdue=%d | user=%s",
            len(notifications), sent_count, len(overdue_tasks), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=batch.summary,
            data=data,
        )
