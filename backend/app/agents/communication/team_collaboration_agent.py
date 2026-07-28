"""
communication/team_collaboration_agent.py

TeamCollaborationAgent — Tier 5 Learning

Summarizes shared project status, prepares team updates,
identifies blockers, and generates collaboration suggestions.

Maps to AgentType.TEAM_COLLABORATION.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.communication.schemas import BlockerItem, CollaborationUpdate
from app.agents.shared.utils import safe_parse_dict, safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput

_PROMPT = """\
You are a team collaboration expert. Analyze the following project data and
generate a concise team status update with blockers and collaboration suggestions.

Project: {project_title}
Status: {project_status}
Deadline: {project_deadline}

Task Summary:
- Total: {total_tasks}
- Completed: {completed}
- In Progress: {in_progress}
- Blocked: {blocked}
- Completion: {completion_pct:.1f}%

Blocked Tasks:
{blocked_tasks_json}

Goals:
{goals_json}

Team Size (if known): {team_size}

Return a JSON object:
{{
  "status_summary": "2-3 sentence project status for the team",
  "progress_percentage": <float 0-100>,
  "blockers": [
    {{
      "title": "blocker title",
      "description": "what is blocking progress",
      "affected_tasks": ["task title 1"],
      "suggested_resolution": "how to resolve this blocker"
    }}
  ],
  "collaboration_suggestions": [
    "specific suggestion to improve team collaboration or unblock work"
  ],
  "update_text": "full team update message ready to share (2-4 paragraphs)"
}}

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.TEAM_COLLABORATION)
class TeamCollaborationAgent(BaseAgent):
    """
    Summarizes shared project status, identifies blockers, and generates
    collaboration suggestions and team update messages.
    """

    agent_type = AgentType.TEAM_COLLABORATION
    description = "Generates team status updates, identifies blockers, and suggests collaboration improvements."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        project_title: str = meta.get("project_title", "Unnamed Project")
        project_status: str = meta.get("project_status", "active")
        project_deadline: str = meta.get("project_deadline", "not set")
        tasks: list[dict] = meta.get("tasks", [])
        goals: list[dict] = meta.get("goals", [])
        team_size: int = int(meta.get("team_size", 1))

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks and context.project_id:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    project_id=context.project_id,
                    limit=50,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and isinstance(result.data, list):
                    tasks = result.data
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        if tool_registry and not goals and context.project_id:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    project_id=context.project_id,
                )
                result = await tool_registry.execute("project.get_goals", ti)
                if result.success and isinstance(result.data, list):
                    goals = result.data
            except Exception:
                self._warn("Could not fetch goals from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        total = len(tasks)
        completed = sum(1 for t in tasks if t.get("status") == "completed")
        in_progress = sum(1 for t in tasks if t.get("status") == "in_progress")
        blocked_tasks = [t for t in tasks if t.get("status") == "blocked"]
        completion_pct = round((completed / total * 100) if total else 0.0, 1)

        memory.remember_user(
            f"Generate team update for project '{project_title}': "
            f"{completion_pct:.1f}% complete."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "project_title": project_title,
                "project_status": project_status,
                "project_deadline": project_deadline,
                "total_tasks": total,
                "completed": completed,
                "in_progress": in_progress,
                "blocked": len(blocked_tasks),
                "completion_pct": completion_pct,
                "blocked_tasks_json": json.dumps(
                    [{"title": t.get("title", ""), "id": str(t.get("id", ""))}
                     for t in blocked_tasks[:10]],
                    indent=2,
                ),
                "goals_json": json.dumps(
                    [{"title": g.get("title", ""), "status": g.get("status", "")}
                     for g in goals[:10]],
                    indent=2,
                ),
                "team_size": team_size,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        blockers: list[BlockerItem] = []
        for item in safe_parse_list(parsed.get("blockers", [])):
            if not isinstance(item, dict):
                continue
            blockers.append(BlockerItem(
                title=item.get("title", ""),
                description=item.get("description", ""),
                affected_tasks=item.get("affected_tasks", []),
                suggested_resolution=item.get("suggested_resolution", ""),
            ))

        update = CollaborationUpdate(
            project_title=project_title,
            status_summary=parsed.get("status_summary", ""),
            progress_percentage=float(parsed.get("progress_percentage", completion_pct)),
            blockers=blockers,
            collaboration_suggestions=safe_parse_list(
                parsed.get("collaboration_suggestions", [])
            ),
            update_text=parsed.get("update_text", ""),
        )

        memory.remember_assistant(
            f"Team update for '{project_title}': {update.progress_percentage:.1f}% complete, "
            f"{len(blockers)} blockers identified."
        )
        await memory.store_long_term(
            content=build_memory_content("team_collaboration", {
                "project": project_title,
                "progress_pct": update.progress_percentage,
                "blocker_count": len(blockers),
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = update.model_dump()
        data["blockers"] = [b.model_dump() for b in blockers]

        self._logger.info(
            "Team update generated | project=%s | progress=%.1f%% | blockers=%d | user=%s",
            project_title, update.progress_percentage, len(blockers), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Team update for '{project_title}': {update.progress_percentage:.1f}% complete, "
                f"{len(blockers)} blockers."
            ),
            data=data,
        )
