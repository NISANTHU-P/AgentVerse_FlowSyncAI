"""
intelligence/risk_prediction_agent.py

RiskPredictionAgent — Tier 4 Intelligence

Analyzes project, goals, tasks, dependencies, deadlines, and progress
to predict risks and produce mitigation recommendations.

Uses the existing prompts/agent/risk_prediction.txt template.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.intelligence.schemas import RiskItem, RiskPredictionResult
from app.agents.shared.utils import safe_parse_list, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager
from app.ai.tools.base_tool import ToolInput


@registry.register(AgentType.RISK_PREDICTION)
class RiskPredictionAgent(BaseAgent):
    """
    Predicts project risks by analyzing tasks, dependencies, deadlines,
    and recent productivity data. Uses the risk_prediction prompt template.
    """

    agent_type = AgentType.RISK_PREDICTION
    description = "Predicts project risks and recommends mitigations."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata

        # ── Gather inputs from metadata or tool registry ──────────────────────
        project_title: str = meta.get("project_title", "Unnamed Project")
        project_deadline: str = meta.get("project_deadline", "not set")
        project_status: str = meta.get("project_status", "active")
        goals: list[dict] = meta.get("goals", [])
        tasks: list[dict] = meta.get("tasks", [])
        productivity_summary: dict = meta.get("productivity_summary", {})
        recent_sessions: list[dict] = meta.get("recent_sessions", [])

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Optionally enrich from tool registry ──────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks and context.project_id:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters={"project_id": context.project_id, "limit": 50},
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and result.data:
                    tasks = result.data if isinstance(result.data, list) else []
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        if tool_registry and not productivity_summary:
            try:
                ti = ToolInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    parameters={"period_days": 7},
                )
                result = await tool_registry.execute("analytics.get_productivity_summary", ti)
                if result.success and result.data:
                    productivity_summary = result.data if isinstance(result.data, dict) else {}
            except Exception:
                self._warn("Could not fetch productivity summary from tool registry.")

        # ── Compute task stats ────────────────────────────────────────────────
        total = len(tasks)
        completed = sum(1 for t in tasks if t.get("status") == "completed")
        in_progress = sum(1 for t in tasks if t.get("status") == "in_progress")
        blocked = sum(1 for t in tasks if t.get("status") == "blocked")
        overdue = sum(1 for t in tasks if t.get("is_overdue") or t.get("overdue"))

        goals_summary = json.dumps(
            [{"title": g.get("title", ""), "status": g.get("status", ""), "deadline": str(g.get("deadline", ""))} for g in goals],
            indent=2,
        )

        memory.remember_user(f"Predict risks for project: {project_title}")

        variables = {
            "project_title": project_title,
            "project_deadline": project_deadline,
            "project_status": project_status,
            "goals_summary": goals_summary,
            "total_tasks": total,
            "completed_tasks": completed,
            "in_progress_tasks": in_progress,
            "blocked_tasks": blocked,
            "overdue_tasks": overdue,
            "productivity_summary": json.dumps(productivity_summary, indent=2),
            "recent_sessions": json.dumps(recent_sessions[:10], indent=2),
        }

        try:
            raw = await llm.complete_agent(
                agent_name="risk_prediction",
                variables=variables,
                expect_json=True,
            )
            items = safe_parse_list(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        risks: list[RiskItem] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            risks.append(RiskItem(
                risk_title=item.get("risk_title", ""),
                description=item.get("description", ""),
                category=item.get("category", "schedule"),
                probability=item.get("probability", "medium"),
                impact=item.get("impact", "medium"),
                risk_score=int(item.get("risk_score", 5)),
                affected_tasks=item.get("affected_tasks", []),
                mitigation=item.get("mitigation", ""),
                early_warning_signs=item.get("early_warning_signs", []),
            ))

        risks.sort(key=lambda r: r.risk_score, reverse=True)

        overall_level = self._overall_level(risks)
        deadline_at_risk = any(r.category == "schedule" and r.probability == "high" for r in risks)
        schedule_at_risk = blocked > 0 or overdue > 0
        recommendations = [r.mitigation for r in risks[:3] if r.mitigation]

        result_obj = RiskPredictionResult(
            risks=risks,
            overall_risk_level=overall_level,
            deadline_at_risk=deadline_at_risk,
            schedule_at_risk=schedule_at_risk,
            confidence_score=0.85,
            recommendations=recommendations,
        )

        memory.remember_assistant(
            f"Identified {len(risks)} risks. Overall level: {overall_level}."
        )
        await memory.store_long_term(
            content=build_memory_content("risk_prediction", {
                "risk_count": len(risks),
                "overall_level": overall_level,
                "project": project_title,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        data = result_obj.model_dump()
        data["risks"] = [r.model_dump() for r in risks]

        self._logger.info(
            "Risks predicted | count=%d | level=%s | user=%s",
            len(risks), overall_level, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Identified {len(risks)} risks. Overall level: {overall_level}.",
            data=data,
        )

    @staticmethod
    def _overall_level(risks: list[RiskItem]) -> str:
        if not risks:
            return "low"
        top_score = risks[0].risk_score
        if top_score >= 9:
            return "critical"
        if top_score >= 7:
            return "high"
        if top_score >= 4:
            return "medium"
        return "low"
