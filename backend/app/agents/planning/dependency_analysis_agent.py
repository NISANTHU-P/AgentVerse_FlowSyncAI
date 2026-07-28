"""
planning/dependency_analysis_agent.py

DependencyAnalysisAgent — Tier 1 Planning

Analyzes the task graph to produce:
  - dependency edges, blocked tasks, critical path.

Routes to: SchedulingAgent
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.shared.schemas import DependencyEdge, DependencyAnalysisResult
from app.agents.shared.prompts import dependency_analysis_vars
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager


@registry.register(AgentType.DEPENDENCY)
class DependencyAnalysisAgent(BaseAgent):
    """
    Analyzes task dependencies, identifies the critical path and blocked tasks.
    """

    agent_type = AgentType.DEPENDENCY
    description = "Analyzes task dependencies and identifies the critical path."
    timeout = 60.0

    async def validate(self, context: AgentContext) -> None:
        if not context.metadata.get("tasks"):
            raise AgentValidationException(
                self.agent_type, "metadata.tasks list is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        tasks: list[dict] = context.metadata["tasks"]

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        memory.remember_user(f"Analyze dependencies for {len(tasks)} tasks.")

        variables = dependency_analysis_vars(tasks=tasks)

        try:
            raw = await llm.complete_agent(
                agent_name="dependency_analysis",
                variables=variables,
                expect_json=True,
            )
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        edges: list[DependencyEdge] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            edges.append(DependencyEdge(
                task_title=item.get("task_title", ""),
                hard_depends_on=item.get("hard_depends_on", []),
                soft_depends_on=item.get("soft_depends_on", []),
                can_run_parallel_with=item.get("can_run_parallel_with", []),
                critical_path=bool(item.get("critical_path", False)),
            ))

        critical_path = [e.task_title for e in edges if e.critical_path]
        blocked = self._find_blocked(edges)
        parallel_groups = self._find_parallel_groups(edges)

        result_obj = DependencyAnalysisResult(
            edges=edges,
            critical_path_tasks=critical_path,
            blocked_tasks=blocked,
            parallelizable_groups=parallel_groups,
        )

        memory.remember_assistant(
            f"Critical path: {len(critical_path)} tasks. Blocked: {len(blocked)}."
        )
        await memory.store_long_term(
            content=build_memory_content("dependency_analysis", {
                "critical_path_length": len(critical_path),
                "blocked_count": len(blocked),
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = {
            "edges": [e.model_dump() for e in edges],
            "critical_path_tasks": critical_path,
            "blocked_tasks": blocked,
            "parallelizable_groups": parallel_groups,
            "total_tasks_analyzed": len(tasks),
        }

        self._logger.info(
            "Dependencies analyzed | critical=%d | blocked=%d | user=%s",
            len(critical_path), len(blocked), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=(
                f"Analyzed {len(tasks)} tasks: "
                f"{len(critical_path)} on critical path, {len(blocked)} blocked."
            ),
            data=data,
            next_agents=[AgentType.SMART_SCHEDULER],
        )

    @staticmethod
    def _find_blocked(edges: list[DependencyEdge]) -> list[str]:
        """Tasks that have hard dependencies are initially blocked."""
        return [e.task_title for e in edges if e.hard_depends_on]

    @staticmethod
    def _find_parallel_groups(edges: list[DependencyEdge]) -> list[list[str]]:
        """Build groups of tasks that can run in parallel."""
        groups: dict[str, list[str]] = {}
        for edge in edges:
            if edge.can_run_parallel_with:
                key = edge.task_title
                groups[key] = [edge.task_title] + edge.can_run_parallel_with
        # Deduplicate overlapping groups
        seen: set[str] = set()
        result = []
        for group in groups.values():
            sig = frozenset(group)
            if sig not in seen:
                seen.add(sig)
                result.append(sorted(group))
        return result
