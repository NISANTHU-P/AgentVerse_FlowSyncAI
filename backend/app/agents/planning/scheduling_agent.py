"""
planning/scheduling_agent.py

SchedulingAgent — Tier 2 Scheduling

Generates a concrete schedule with:
  - work sessions, calendar suggestions, estimated completion date.

Routes to: PriorityOptimizationAgent
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.schemas import ScheduledBlock, ScheduleResult
from app.agents.shared.prompts import scheduling_vars
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager


@registry.register(AgentType.SMART_SCHEDULER)
class SchedulingAgent(BaseAgent):
    """
    Generates an optimized schedule for a task list respecting user availability
    and existing calendar events.
    """

    agent_type = AgentType.SMART_SCHEDULER
    description = "Generates an optimized work schedule for a task list."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.metadata.get("tasks"):
            raise AgentValidationException(
                self.agent_type, "metadata.tasks list is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        tasks: list[dict] = context.metadata["tasks"]
        calendar_events: list[dict] = context.metadata.get("calendar_events", [])
        availability: str = context.metadata.get("availability_windows", "9am-6pm weekdays")
        preferred_hours: str = context.metadata.get("preferred_hours", "9am-5pm")
        focus_minutes: int = int(context.metadata.get("focus_session_minutes", 90))
        break_minutes: int = int(context.metadata.get("break_minutes", 15))
        peak_time: str = context.metadata.get("peak_time", "morning")
        max_daily_hours: int = int(context.metadata.get("max_daily_hours", 8))

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # Optionally pull existing schedules from tools
        tool_registry = context.metadata.get("_tool_registry")
        if tool_registry and context.user_id:
            try:
                from app.ai.tools.base_tool import ToolInput
                tool_input = ToolInput(user_id=context.user_id, parameters={})
                schedule_result = await tool_registry.execute("calendar.get_schedules", tool_input)
                if schedule_result.success and schedule_result.data:
                    calendar_events.extend(schedule_result.data.get("schedules", []))
            except Exception:
                self._warn("Could not fetch existing schedules from tool registry.")

        memory.remember_user(f"Schedule {len(tasks)} tasks.")

        variables = scheduling_vars(
            tasks=tasks,
            availability_windows=availability,
            calendar_events=calendar_events,
            preferred_hours=preferred_hours,
            focus_session_minutes=focus_minutes,
            break_minutes=break_minutes,
            peak_time=peak_time,
            max_daily_hours=max_daily_hours,
        )

        try:
            raw = await llm.complete_agent(
                agent_name="scheduling",
                variables=variables,
                expect_json=True,
            )
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        blocks: list[ScheduledBlock] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            blocks.append(ScheduledBlock(
                task_title=item.get("task_title", ""),
                scheduled_start=item.get("scheduled_start", ""),
                scheduled_end=item.get("scheduled_end", ""),
                date=item.get("date", ""),
                session_type=item.get("session_type", "focus"),
                notes=item.get("notes", ""),
            ))

        estimated_completion = blocks[-1].date if blocks else ""
        total_hours = self._calc_total_hours(blocks)
        calendar_suggestions = self._build_suggestions(blocks)

        memory.remember_assistant(
            f"Scheduled {len(blocks)} sessions. Completion: {estimated_completion}."
        )
        await memory.store_long_term(
            content=build_memory_content("scheduling", {
                "session_count": len(blocks),
                "estimated_completion": estimated_completion,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = {
            "schedule": [b.model_dump() for b in blocks],
            "estimated_completion_date": estimated_completion,
            "total_scheduled_hours": total_hours,
            "calendar_suggestions": calendar_suggestions,
            "session_count": len(blocks),
        }

        self._logger.info(
            "Schedule generated | sessions=%d | completion=%s | user=%s",
            len(blocks), estimated_completion, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Scheduled {len(blocks)} work sessions. Est. completion: {estimated_completion}.",
            data=data,
            next_agents=[AgentType.PRIORITY],
        )

    @staticmethod
    def _calc_total_hours(blocks: list[ScheduledBlock]) -> float:
        """Approximate total hours from scheduled blocks (placeholder)."""
        return round(len(blocks) * 1.5, 1)

    @staticmethod
    def _build_suggestions(blocks: list[ScheduledBlock]) -> list[str]:
        dates = sorted({b.date for b in blocks if b.date})
        return [f"Block time on {d}" for d in dates[:5]]
