"""
planning/goal_understanding_agent.py

GoalUnderstandingAgent — Tier 1 Planning

Accepts a natural language goal and extracts structured understanding:
  - objective, scope, constraints, success criteria, assumptions,
    estimated complexity.

Routes to: TaskDecompositionAgent
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException
from app.agents.shared.schemas import GoalAnalysis
from app.agents.shared.prompts import goal_understanding_vars
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager


@registry.register(AgentType.GOAL_UNDERSTANDING)
class GoalUnderstandingAgent(BaseAgent):
    """
    Parses a natural language goal into a structured GoalAnalysis.
    Uses the existing goal_understanding prompt template.
    """

    agent_type = AgentType.GOAL_UNDERSTANDING
    description = "Understands and structures a user's natural language goal."
    timeout = 60.0

    async def validate(self, context: AgentContext) -> None:
        goal = context.metadata.get("user_goal", "")
        if not goal or not goal.strip():
            from app.agents.base.exceptions import AgentValidationException
            raise AgentValidationException(
                self.agent_type, "metadata.user_goal is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        user_goal: str = context.metadata["user_goal"]
        active_projects: list = context.metadata.get("active_projects", [])
        current_workload: str = context.metadata.get("current_workload", "moderate")
        deadline_pressure: str = context.metadata.get("deadline_pressure", "normal")

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # Store user input in conversation memory
        memory.remember_user(user_goal)

        # Retrieve any relevant long-term context
        past = await memory.search_long_term(user_goal, top_k=3)
        past_context = " ".join(r.document.content for r in past) if past else ""
        if past_context:
            self._warn("Using past memory context for goal understanding.")

        variables = goal_understanding_vars(
            user_goal=user_goal,
            active_projects=active_projects,
            current_workload=current_workload,
            deadline_pressure=deadline_pressure,
        )

        try:
            raw = await llm.complete_agent(
                agent_name="goal_understanding",
                variables=variables,
                expect_json=True,
            )
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        # Map LLM output → GoalAnalysis schema
        analysis = GoalAnalysis(
            objective=parsed.get("title", user_goal[:80]),
            scope=parsed.get("description", ""),
            constraints=parsed.get("potential_blockers", []),
            success_criteria=parsed.get("success_criteria", []),
            assumptions=[],
            estimated_complexity=self._map_complexity(
                parsed.get("estimated_duration_days", 0)
            ),
            category=parsed.get("category", "other"),
            priority=parsed.get("priority", "medium"),
            estimated_duration_days=parsed.get("estimated_duration_days", 0),
            confidence_score=parsed.get("confidence_score", 0.8),
        )

        # Store assistant response and persist to long-term memory
        memory.remember_assistant(analysis.objective)
        await memory.store_long_term(
            content=build_memory_content("goal_understanding", analysis.model_dump()),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = analysis.model_dump()
        data["raw_goal"] = user_goal
        data["suggested_deadline"] = parsed.get("suggested_deadline")
        data["requires_collaboration"] = parsed.get("requires_collaboration", False)

        self._logger.info(
            "Goal understood | complexity=%s | priority=%s | user=%s",
            analysis.estimated_complexity, analysis.priority, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Goal understood: {analysis.objective}",
            data=data,
            next_agents=[AgentType.TASK_DECOMPOSITION],
        )

    @staticmethod
    def _map_complexity(days: int) -> str:
        if days <= 3:
            return "low"
        if days <= 14:
            return "medium"
        if days <= 60:
            return "high"
        return "very_high"
