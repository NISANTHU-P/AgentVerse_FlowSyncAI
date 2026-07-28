"""
planning/resource_allocation_agent.py

ResourceAllocationAgent — Tier 1 Planning

Suggests:
  - time allocation per task
  - focus type (deep / shallow / collaborative)
  - parallel work opportunities
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.schemas import ResourceAllocation
from app.agents.shared.prompts import resource_allocation_vars
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_RESOURCE_PROMPT = """\
You are a resource allocation expert. Given the following task list and
available hours per day, suggest optimal time and focus allocation.

Tasks:
{task_list}

Available hours per day: {available_hours_per_day}
Context: {context}

For each task return a JSON object:
{{
  "task_title": "task title",
  "recommended_daily_hours": <float>,
  "focus_type": "deep | shallow | collaborative",
  "parallel_opportunities": ["title of task that can run in parallel"],
  "notes": "any allocation notes"
}}

Return a JSON array of these objects. No explanation.
"""


@registry.register(AgentType.FOCUS_MANAGEMENT)
class ResourceAllocationAgent(BaseAgent):
    """
    Allocates time and focus resources across tasks, identifying parallel
    work opportunities to maximize throughput.
    """

    agent_type = AgentType.FOCUS_MANAGEMENT
    description = "Suggests time allocation, focus type, and parallel work opportunities."
    timeout = 60.0

    async def validate(self, context: AgentContext) -> None:
        if not context.metadata.get("tasks"):
            raise AgentValidationException(
                self.agent_type, "metadata.tasks list is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        tasks: list[dict] = context.metadata["tasks"]
        available_hours: float = float(context.metadata.get("available_hours_per_day", 8.0))
        extra_context: str = context.metadata.get("context", "")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        memory.remember_user(f"Allocate resources for {len(tasks)} tasks.")

        variables = resource_allocation_vars(
            tasks=tasks,
            available_hours_per_day=available_hours,
            context=extra_context,
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_RESOURCE_PROMPT,
            variables=variables,
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        allocations: list[ResourceAllocation] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            allocations.append(ResourceAllocation(
                task_title=item.get("task_title", ""),
                recommended_daily_hours=float(item.get("recommended_daily_hours", 1.0)),
                focus_type=item.get("focus_type", "deep"),
                parallel_opportunities=item.get("parallel_opportunities", []),
                notes=item.get("notes", ""),
            ))

        parallel_pairs = [
            a.task_title for a in allocations if a.parallel_opportunities
        ]

        memory.remember_assistant(
            f"Allocated resources for {len(allocations)} tasks. "
            f"{len(parallel_pairs)} have parallel opportunities."
        )
        await memory.store_long_term(
            content=build_memory_content("resource_allocation", {
                "task_count": len(allocations),
                "parallel_count": len(parallel_pairs),
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = {
            "allocations": [a.model_dump() for a in allocations],
            "task_count": len(allocations),
            "parallel_opportunity_tasks": parallel_pairs,
            "total_daily_hours_allocated": round(
                sum(a.recommended_daily_hours for a in allocations), 2
            ),
        }

        self._logger.info(
            "Resources allocated | tasks=%d | parallel=%d | user=%s",
            len(allocations), len(parallel_pairs), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Allocated resources for {len(allocations)} tasks.",
            data=data,
        )
