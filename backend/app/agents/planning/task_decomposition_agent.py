"""
planning/task_decomposition_agent.py

TaskDecompositionAgent — Tier 1 Planning

Breaks a structured goal into an executable task list with:
  - task list, estimated effort, dependencies, milestones.

Routes to: DependencyAnalysisAgent
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.schemas import TaskItem, TaskDecompositionResult
from app.agents.shared.prompts import task_decomposition_vars
from app.agents.shared.utils import safe_parse_list, sum_estimated_hours, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager


@registry.register(AgentType.TASK_DECOMPOSITION)
class TaskDecompositionAgent(BaseAgent):
    """
    Decomposes a goal into a concrete, ordered task list.
    Reads goal data from context.metadata (set by GoalUnderstandingAgent output).
    """

    agent_type = AgentType.TASK_DECOMPOSITION
    description = "Breaks a goal into an executable task list with effort estimates."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.metadata.get("objective") and not context.metadata.get("goal_title"):
            raise AgentValidationException(
                self.agent_type,
                "metadata must contain 'objective' or 'goal_title'.",
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        # Accept data from GoalUnderstandingAgent output or direct metadata
        goal_title: str = context.metadata.get("objective") or context.metadata.get("goal_title", "")
        goal_description: str = context.metadata.get("scope") or context.metadata.get("goal_description", "")
        success_criteria: list = context.metadata.get("success_criteria", [])
        estimated_duration_days: int = context.metadata.get("estimated_duration_days", 7)
        priority: str = context.metadata.get("priority", "medium")
        deadline: str = context.metadata.get("suggested_deadline") or context.metadata.get("deadline", "")
        existing_tasks: list = context.metadata.get("existing_tasks", [])

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        memory.remember_user(f"Decompose goal: {goal_title}")

        variables = task_decomposition_vars(
            goal_title=goal_title,
            goal_description=goal_description,
            success_criteria=success_criteria,
            estimated_duration_days=estimated_duration_days,
            priority=priority,
            deadline=deadline,
            existing_tasks=existing_tasks,
        )

        try:
            raw = await llm.complete_agent(
                agent_name="task_decomposition",
                variables=variables,
                expect_json=True,
            )
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        tasks = []
        for item in items:
            if not isinstance(item, dict):
                continue
            tasks.append(TaskItem(
                title=item.get("title", ""),
                description=item.get("description", ""),
                estimated_hours=float(item.get("estimated_hours", 1.0)),
                priority=item.get("priority", "medium"),
                suggested_order=int(item.get("suggested_order", 1)),
                depends_on_titles=item.get("depends_on_titles", []),
                tags=item.get("tags", []),
                can_parallelize=bool(item.get("can_parallelize", False)),
            ))

        total_hours = sum_estimated_hours([t.model_dump() for t in tasks])
        milestones = self._extract_milestones(tasks)

        result_obj = TaskDecompositionResult(
            tasks=tasks,
            total_estimated_hours=total_hours,
            milestones=milestones,
        )

        memory.remember_assistant(f"Decomposed into {len(tasks)} tasks.")
        await memory.store_long_term(
            content=build_memory_content("task_decomposition", {"goal": goal_title, "task_count": len(tasks)}),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = {
            "tasks": [t.model_dump() for t in tasks],
            "total_estimated_hours": total_hours,
            "milestones": milestones,
            "goal_title": goal_title,
            "task_count": len(tasks),
        }

        self._logger.info(
            "Tasks decomposed | count=%d | hours=%.1f | user=%s",
            len(tasks), total_hours, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Decomposed '{goal_title}' into {len(tasks)} tasks ({total_hours:.1f}h total).",
            data=data,
            next_agents=[AgentType.DEPENDENCY],
        )

    @staticmethod
    def _extract_milestones(tasks: list[TaskItem]) -> list[str]:
        """Identify milestone tasks: high/critical priority with no dependents."""
        high_priority = [
            t.title for t in tasks
            if t.priority in ("critical", "high") and not t.depends_on_titles
        ]
        return high_priority[:5]  # cap at 5 milestones
