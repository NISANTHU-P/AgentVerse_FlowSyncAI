"""
execution/documentation_agent.py

DocumentationAgent — Tier 6 Reporting

Summarizes completed work, stores documentation via DocumentationTool,
generates markdown reports, and produces meeting notes.

Maps to AgentType.DOCUMENTATION.
"""

from __future__ import annotations

import json

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.execution.schemas import DocumentationResult
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a technical documentation expert. Generate clear, structured documentation
based on the following project context.

Documentation Type: {doc_type}
Project: {project_title}
Period: {period}

Completed Tasks ({completed_count}):
{completed_tasks_json}

Goals Progress:
{goals_json}

Key Metrics:
- Completion rate: {completion_pct:.1f}%
- Total tasks: {total_tasks}
- Blocked tasks: {blocked_count}

Additional Context:
{extra_context}

Generate a JSON object:
{{
  "title": "document title",
  "content": "full markdown content of the document",
  "tags": ["tag1", "tag2", "tag3"]
}}

For "content", use proper markdown with headers (##), bullet points, and code blocks where appropriate.
For doc_type "meeting_notes": include Attendees, Agenda, Discussion, Action Items, Next Steps sections.
For doc_type "report": include Executive Summary, Progress, Metrics, Risks, Next Steps sections.
For doc_type "summary": include Overview, Completed Work, Pending Items, Key Insights sections.

Return only the JSON object. No explanation.
"""


@registry.register(AgentType.DOCUMENTATION)
class DocumentationAgent(BaseAgent):
    """
    Generates and stores project documentation: summaries, reports,
    meeting notes, and changelogs. Persists via DocumentationTool.
    """

    agent_type = AgentType.DOCUMENTATION
    description = "Generates and stores project documentation, reports, and meeting notes."
    timeout = 120.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        doc_type: str = meta.get("doc_type", "summary")
        project_title: str = meta.get("project_title", "Unnamed Project")
        period: str = meta.get("period", "current sprint")
        tasks: list[dict] = meta.get("tasks", [])
        goals: list[dict] = meta.get("goals", [])
        extra_context: str = meta.get("extra_context", "")
        store_document: bool = meta.get("store_document", True)

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        # ── Enrich from tool registry ─────────────────────────────────────────
        tool_registry = meta.get("_tool_registry")
        if tool_registry and not tasks:
            try:
                from app.ai.tools.task_tool import GetTasksInput
                ti = GetTasksInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    limit=50,
                    project_id=context.project_id,
                )
                result = await tool_registry.execute("task.get_tasks", ti)
                if result.success and isinstance(result.data, list):
                    tasks = result.data
            except Exception:
                self._warn("Could not fetch tasks from tool registry.")

        if tool_registry and not goals and context.project_id:
            try:
                from app.ai.tools.project_tool import GetGoalsInput
                ti = GetGoalsInput(user_id=context.user_id, request_id=context.request_id, project_id=context.project_id)
                result = await tool_registry.execute("project.get_goals", ti)
                if result.success and isinstance(result.data, list):
                    goals = result.data
            except Exception:
                self._warn("Could not fetch goals from tool registry.")

        # ── Compute stats ─────────────────────────────────────────────────────
        total_tasks = len(tasks)
        completed_tasks = [t for t in tasks if t.get("status") == "completed"]
        blocked_count = sum(1 for t in tasks if t.get("status") == "blocked")
        completion_pct = round(
            (len(completed_tasks) / total_tasks * 100) if total_tasks else 0.0, 1
        )

        memory.remember_user(
            f"Generate {doc_type} documentation for project '{project_title}'."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "doc_type": doc_type,
                "project_title": project_title,
                "period": period,
                "completed_count": len(completed_tasks),
                "completed_tasks_json": json.dumps(
                    [{"title": t.get("title", ""), "actual_hours": t.get("actual_hours", 0)}
                     for t in completed_tasks[:20]],
                    indent=2,
                ),
                "goals_json": json.dumps(
                    [{"title": g.get("title", ""), "status": g.get("status", "")}
                     for g in goals[:10]],
                    indent=2,
                ),
                "completion_pct": completion_pct,
                "total_tasks": total_tasks,
                "blocked_count": blocked_count,
                "extra_context": extra_context or "None provided.",
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        title: str = parsed.get("title", f"{project_title} — {doc_type.title()}")
        content: str = parsed.get("content", "")
        tags: list[str] = parsed.get("tags", [doc_type, project_title])

        # ── Store via documentation tool ──────────────────────────────────────
        document_id = ""
        if store_document and tool_registry and content:
            try:
                from app.ai.tools.documentation_tool import StoreDocumentInput
                ti = StoreDocumentInput(
                    user_id=context.user_id,
                    request_id=context.request_id,
                    content=content,
                    doc_type=doc_type,
                    tags=tags,
                    project_id=context.project_id or "",
                )
                result = await tool_registry.execute("documentation.store", ti)
                if result.success and result.data:
                    document_id = result.data.get("document_id", "")
            except Exception:
                self._warn("Could not store document via documentation tool.")

        doc_result = DocumentationResult(
            title=title,
            content=content,
            doc_type=doc_type,
            tags=tags,
            document_id=document_id,
            word_count=len(content.split()),
        )

        memory.remember_assistant(
            f"Generated {doc_type}: '{title}' ({doc_result.word_count} words)."
        )
        await memory.store_long_term(
            content=build_memory_content("documentation", {
                "title": title,
                "doc_type": doc_type,
                "word_count": doc_result.word_count,
                "document_id": document_id,
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        self._logger.info(
            "Documentation generated | type=%s | words=%d | stored=%s | user=%s",
            doc_type, doc_result.word_count, bool(document_id), context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Generated {doc_type}: '{title}' ({doc_result.word_count} words).",
            data=doc_result.model_dump(),
        )
