"""
planning/priority_optimization_agent.py

PriorityOptimizationAgent — Tier 1 Planning

Optimizes task priority based on:
  deadline, effort, dependency, importance, urgency.
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.schemas import PrioritizedTask
from app.agents.shared.prompts import priority_optimization_vars
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PRIORITY_PROMPT = """\
You are a priority optimization expert. Given the following task list, optimize
the priority of each task based on: deadline pressure, effort required,
dependency chain position, business importance, and urgency.

Tasks:
{task_list}

Deadline: {deadline}
Context: {context}

Return a JSON array where each object has:
{{
  "title": "task title",
  "priority_score": <float 0.0-1.0, higher = more urgent>,
  "priority_label": "critical | high | medium | low",
  "reasoning": "brief explanation",
  "deadline_factor": <float 0.0-1.0>,
  "effort_factor": <float 0.0-1.0>,
  "dependency_factor": <float 0.0-1.0>,
  "importance_factor": <float 0.0-1.0>,
  "urgency_factor": <float 0.0-1.0>
}}

Return only the JSON array. No explanation.
"""


@registry.register(AgentType.PRIORITY)
class PriorityOptimizationAgent(BaseAgent):
    """
    Scores and re-orders tasks by priority using multi-factor analysis.
    Uses an inline prompt since no file template exists for this agent.
    """

    agent_type = AgentType.PRIORITY
    description = "Optimizes task priority using deadline, effort, dependency, importance, and urgency."
    timeout = 60.0

    async def validate(self, context: AgentContext) -> None:
        if not context.metadata.get("tasks"):
            raise AgentValidationException(
                self.agent_type, "metadata.tasks list is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        tasks: list[dict] = context.metadata["tasks"]
        deadline: str = context.metadata.get("deadline", "not set")
        extra_context: str = context.metadata.get("context", "")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        memory.remember_user(f"Optimize priority for {len(tasks)} tasks.")

        variables = priority_optimization_vars(
            tasks=tasks,
            deadline=deadline,
            context=extra_context,
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PRIORITY_PROMPT,
            variables=variables,
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        prioritized: list[PrioritizedTask] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            prioritized.append(PrioritizedTask(
                title=item.get("title", ""),
                priority_score=float(item.get("priority_score", 0.5)),
                priority_label=item.get("priority_label", "medium"),
                reasoning=item.get("reasoning", ""),
                deadline_factor=float(item.get("deadline_factor", 0.0)),
                effort_factor=float(item.get("effort_factor", 0.0)),
                dependency_factor=float(item.get("dependency_factor", 0.0)),
                importance_factor=float(item.get("importance_factor", 0.0)),
                urgency_factor=float(item.get("urgency_factor", 0.0)),
            ))

        # Sort descending by priority_score
        prioritized.sort(key=lambda t: t.priority_score, reverse=True)

        memory.remember_assistant(
            f"Prioritized {len(prioritized)} tasks. Top: {prioritized[0].title if prioritized else 'none'}."
        )
        await memory.store_long_term(
            content=build_memory_content("priority_optimization", {
                "task_count": len(prioritized),
                "top_task": prioritized[0].title if prioritized else "",
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = {
            "prioritized_tasks": [t.model_dump() for t in prioritized],
            "task_count": len(prioritized),
            "top_priority_task": prioritized[0].title if prioritized else "",
        }

        self._logger.info(
            "Priority optimized | tasks=%d | top=%s | user=%s",
            len(prioritized),
            data["top_priority_task"],
            context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Optimized priority for {len(prioritized)} tasks.",
            data=data,
        )
