"""
execution/calendar_integration_agent.py

CalendarIntegrationAgent — Tier 2 Scheduling

Reads schedules and calendar events, detects conflicts,
suggests available time slots, and recommends schedule adjustments.

Maps to AgentType.CALENDAR_INTEGRATION.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.execution.schemas import ConflictItem, TimeSlot, CalendarAnalysisResult
from app.agents.shared.utils import safe_parse_list, safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a calendar integration expert. Analyze the following schedule blocks
and calendar events to detect conflicts and suggest available time slots.

Scheduled Work Blocks ({schedule_count}):
{schedules_json}

Calendar Events ({event_count}):
{events_json}

User Preferences:
- Preferred working hours: {preferred_hours}
- Focus session length: {focus_minutes} minutes
- Max daily hours: {max_daily_hours}

Detect conflicts and suggest available slots. Return a JSON object:
{{
  "conflicts": [
    {{
      "event_title": "calendar event title",
      "conflict_start": "ISO datetime",
      "conflict_end": "ISO datetime",
      "conflicting_task": "task title if applicable",
      "severity": "low | medium | high"
    }}
  ],
  "available_slots": [
    {{
      "date": "YYYY-MM-DD",
      "start_time": "HH:MM",
      "end_time": "HH:MM",
      "duration_hours": <float>,
      "notes": "optional note"
    }}
  ],
  "schedule_adjustments": [
    "Specific recommendation to resolve conflict or optimize schedule"
  ],
  "busiest_day": "YYYY-MM-DD or day name"
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.CALENDAR_INTEGRATION)
class CalendarIntegrationAgent(BaseAgent):
    """
    Reads schedules and calendar events, detects conflicts,
    suggests available time slots, and recommends adjustments.
    """

    agent_type = AgentType.CALENDAR_INTEGRATION
    description = "Detects calendar conflicts and suggests available time slots."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        schedules: list[dict] = meta.get("schedules", [])
        calendar_events: list[dict] = meta.get("calendar_events", [])
        preferred_hours: str = meta.get("preferred_hours", "9am-6pm")
        focus_minutes: int = int(meta.get("focus_session_minutes", 90))
        max_daily_hours: int = int(meta.get("max_daily_hours", 8))

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not schedules:
            try:
                from app.ai.tools.calendar_tool import GetSchedulesInput
                ti = GetSchedulesInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    project_id=context.project_id,
                )
                result = await tool_registry.execute("calendar.get_schedules", ti)
                if result.success and isinstance(result.data, list):
                    schedules = result.data
            except Exception:
                self._warn("Could not fetch schedules from tool registry.")

        if tool_registry and not calendar_events:
            try:
                from datetime import date, timedelta
                from app.ai.tools.calendar_tool import GetCalendarEventsInput
                today = date.today()
                ti = GetCalendarEventsInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    start_date=today.isoformat(),
                    end_date=(today + timedelta(days=14)).isoformat(),
                )
                result = await tool_registry.execute("calendar.get_events", ti)
                if result.success and isinstance(result.data, list):
                    calendar_events = result.data
            except Exception:
                self._warn("Could not fetch calendar events from tool registry.")

        memory.remember_user(
            f"Analyze calendar: {len(schedules)} scheduled blocks, "
            f"{len(calendar_events)} calendar events."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "schedule_count": len(schedules),
                "schedules_json": json.dumps(schedules[:20], indent=2, default=str),
                "event_count": len(calendar_events),
                "events_json": json.dumps(calendar_events[:20], indent=2, default=str),
                "preferred_hours": preferred_hours,
                "focus_minutes": focus_minutes,
                "max_daily_hours": max_daily_hours,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        conflicts: list[ConflictItem] = []
        for item in safe_parse_list(parsed.get("conflicts", [])):
            if not isinstance(item, dict):
                continue
            conflicts.append(ConflictItem(
                event_title=item.get("event_title", ""),
                conflict_start=item.get("conflict_start", ""),
                conflict_end=item.get("conflict_end", ""),
                conflicting_task=item.get("conflicting_task", ""),
                severity=item.get("severity", "medium"),
            ))

        available_slots: list[TimeSlot] = []
        for item in safe_parse_list(parsed.get("available_slots", [])):
            if not isinstance(item, dict):
                continue
            available_slots.append(TimeSlot(
                date=item.get("date", ""),
                start_time=item.get("start_time", ""),
                end_time=item.get("end_time", ""),
                duration_hours=float(item.get("duration_hours", 0.0)),
                notes=item.get("notes", ""),
            ))

        adjustments: list[str] = safe_parse_list(parsed.get("schedule_adjustments", []))
        busiest_day: str = parsed.get("busiest_day", "")

        result_obj = CalendarAnalysisResult(
            conflicts=conflicts,
            available_slots=available_slots,
            schedule_adjustments=adjustments,
            conflict_count=len(conflicts),
            busiest_day=busiest_day,
        )

        memory.remember_assistant(
            f"Found {len(conflicts)} conflicts, {len(available_slots)} available slots."
        )
        await memory.store_long_term(
            content=build_memory_content("calendar_integration", {
                "conflict_count": len(conflicts),
                "available_slots": len(available_slots),
                "busiest_day": busiest_day,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = result_obj.model_dump()
        data["conflicts"] = [c.model_dump() for c in conflicts]
        data["available_slots"] = [s.model_dump() for s in available_slots]

        self._logger.info(
            "Calendar analyzed | conflicts=%d | slots=%d | user=%s",
            len(conflicts), len(available_slots), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Found {len(conflicts)} conflicts and "
                f"{len(available_slots)} available time slots."
            ),
            data=data,
        )
