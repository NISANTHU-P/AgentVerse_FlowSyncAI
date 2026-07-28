"""
intelligence/bottleneck_detection_agent.py

BottleneckDetectionAgent — Tier 4 Intelligence

Analyzes dependency graph, critical path, blocked tasks, resource
conflicts, and calendar conflicts to identify bottlenecks.

Maps to AgentType.RESEARCH_ASSISTANT (Tier 4 Intelligence).
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.intelligence.schemas import Bottleneck, BottleneckDetectionResult
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a project bottleneck detection expert. Analyze the following task
dependency graph, blocked tasks, and resource data to identify bottlenecks.

Tasks ({task_count} total):
{tasks_summary}

Dependency Edges:
{dependency_edges}

Blocked Tasks:
{blocked_tasks}

Critical Path Tasks:
{critical_path}

Calendar Conflicts:
{calendar_conflicts}

Resource Constraints:
{resource_constraints}

Identify all bottlenecks and return a JSON array:
[
  {{
    "title": "short bottleneck name",
    "severity": "critical | high | medium | low",
    "category": "dependency | resource | calendar | scope | process",
    "root_cause": "explanation of why this is a bottleneck",
    "affected_tasks": ["task title 1", "task title 2"],
    "recommended_actions": ["action 1", "action 2"],
    "estimated_delay_days": <float>
  }}
]

Return only the JSON array. No explanation.
"""


@registry.register(AgentType.RESEARCH_ASSISTANT)
class BottleneckDetectionAgent(BaseAgent):
    """
    Detects bottlenecks in the task dependency graph, critical path,
    and resource/calendar conflicts.
    """

    agent_type = AgentType.RESEARCH_ASSISTANT
    description = "Detects project bottlenecks from dependency graph, blocked tasks, and resource conflicts."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        tasks: list[dict] = meta.get("tasks", [])
        dependency_edges: list[dict] = meta.get("dependency_edges", [])
        blocked_tasks: list[str] = meta.get("blocked_tasks", [])
        critical_path: list[str] = meta.get("critical_path_tasks", [])
        calendar_conflicts: list[dict] = meta.get("calendar_conflicts", [])
        resource_constraints: str = meta.get("resource_constraints", "No specific constraints provided.")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks and context.project_id:
            try:
                from app.ai.tools.task_tool import GetTasksInput
                ti = GetTasksInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    project_id=context.project_id,
                    limit=50,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and result.data:
                    tasks = result.data if isinstance(result.data, list) else []
                    blocked_tasks = [
                        t.get("title", "") for t in tasks
                        if t.get("status") == "blocked"
                    ]
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        memory.remember_user(f"Detect bottlenecks in {len(tasks)} tasks.")

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "task_count": len(tasks),
                "tasks_summary": json.dumps(
                    [{"title": t.get("title", ""), "status": t.get("status", ""), "priority": t.get("priority", "")} for t in tasks],
                    indent=2,
                ),
                "dependency_edges": json.dumps(dependency_edges[:20], indent=2),
                "blocked_tasks": json.dumps(blocked_tasks, indent=2),
                "critical_path": json.dumps(critical_path, indent=2),
                "calendar_conflicts": json.dumps(calendar_conflicts[:10], indent=2),
                "resource_constraints": resource_constraints,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        bottlenecks: list[Bottleneck] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            bottlenecks.append(Bottleneck(
                title=item.get("title", ""),
                severity=item.get("severity", "medium"),
                category=item.get("category", "dependency"),
                root_cause=item.get("root_cause", ""),
                affected_tasks=item.get("affected_tasks", []),
                recommended_actions=item.get("recommended_actions", []),
                estimated_delay_days=float(item.get("estimated_delay_days", 0.0)),
            ))

        bottlenecks.sort(
            key=lambda b: {"critical": 4, "high": 3, "medium": 2, "low": 1}.get(b.severity, 0),
            reverse=True,
        )

        critical_count = sum(1 for b in bottlenecks if b.severity == "critical")
        total_delay = round(sum(b.estimated_delay_days for b in bottlenecks), 1)
        immediate_actions = [
            action
            for b in bottlenecks[:3]
            for action in b.recommended_actions[:1]
        ]

        result_obj = BottleneckDetectionResult(
            bottlenecks=bottlenecks,
            critical_count=critical_count,
            total_estimated_delay_days=total_delay,
            immediate_actions=immediate_actions,
        )

        memory.remember_assistant(
            f"Detected {len(bottlenecks)} bottlenecks ({critical_count} critical). "
            f"Est. delay: {total_delay} days."
        )
        await memory.store_long_term(
            content=build_memory_content("bottleneck_detection", {
                "bottleneck_count": len(bottlenecks),
                "critical_count": critical_count,
                "total_delay_days": total_delay,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = result_obj.model_dump()
        data["bottlenecks"] = [b.model_dump() for b in bottlenecks]

        self._logger.info(
            "Bottlenecks detected | count=%d | critical=%d | delay=%.1fd | user=%s",
            len(bottlenecks), critical_count, total_delay, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Detected {len(bottlenecks)} bottlenecks "
                f"({critical_count} critical, ~{total_delay} days estimated delay)."
            ),
            data=data,
        )
