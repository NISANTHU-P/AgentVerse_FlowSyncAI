"""
communication/communication_agent.py

CommunicationAgent — Tier 5 Learning

Generates professional emails, Slack/Teams messages, summarizes
conversations, rewrites messages, and produces structured communication output.

Maps to AgentType.COMMUNICATION.
"""

from __future__ import annotations

from app.agents.base import (
    AgentType, AgentContext, AgentResult, BaseAgent, registry,
)
from app.agents.base.exceptions import AgentExecutionException, AgentValidationException
from app.agents.communication.schemas import CommunicationOutput
from app.agents.shared.utils import safe_parse_dict, build_memory_content
from app.ai.factory import create_llm_service, create_memory_manager

_PROMPT = """\
You are a professional communication expert. Generate the requested communication
output based on the following context.

Output Type: {output_type}
Tone: {tone}
Recipient/Channel: {recipient}

Request:
{request}

Context / Background:
{context}

Key Points to Include:
{key_points}

{type_instructions}

Return a JSON object:
{{
  "subject": "email subject line (empty string if not email)",
  "body": "full message body",
  "tone": "{tone}",
  "channel": "channel name if slack/teams, else empty string"
}}

Return only the JSON object. No explanation.
"""

_TYPE_INSTRUCTIONS = {
    "email": (
        "Format as a professional email with greeting, body paragraphs, and sign-off. "
        "Include a clear subject line."
    ),
    "slack": (
        "Format as a concise Slack message. Use *bold* for emphasis, bullet points "
        "where appropriate. Keep it under 300 words."
    ),
    "teams": (
        "Format as a Microsoft Teams message. Use **bold** for emphasis. "
        "Keep it professional and concise."
    ),
    "summary": (
        "Summarize the provided conversation or content into key points. "
        "Use bullet points for clarity."
    ),
    "rewrite": (
        "Rewrite the provided message to match the requested tone while preserving "
        "all key information."
    ),
    "chat": (
        "Respond naturally and helpfully to the user's message as an AI productivity assistant. "
        "If the user says hello or greets you, respond with a warm, friendly greeting and briefly "
        "introduce yourself as FlowSync AI — a multi-agent productivity assistant. "
        "Mention what you can help with (planning goals, scheduling tasks, reviewing progress, etc.). "
        "Keep your response concise and conversational."
    ),
}


@registry.register(AgentType.COMMUNICATION)
class CommunicationAgent(BaseAgent):
    """
    Generates professional emails, Slack/Teams messages, conversation
    summaries, and message rewrites.
    """

    agent_type = AgentType.COMMUNICATION
    description = "Generates professional emails, messages, summaries, and rewrites."
    timeout = 90.0

    async def validate(self, context: AgentContext) -> None:
        if not context.user_id:
            raise AgentValidationException(self.agent_type, "user_id is required.")
        if not context.metadata.get("request"):
            raise AgentValidationException(
                self.agent_type, "metadata.request is required."
            )

    async def execute(self, context: AgentContext) -> AgentResult:
        meta = context.metadata
        output_type: str = meta.get("output_type", "email")
        tone: str = meta.get("tone", "professional")
        recipient: str = meta.get("recipient", "")
        request: str = meta.get("request", "")
        background_context: str = meta.get("context", "")
        key_points: list[str] = meta.get("key_points", [])

        llm = create_llm_service()
        memory = create_memory_manager(
            session_id=context.request_id,
            agent_name=self.agent_type.value,
        )

        memory.remember_user(
            f"Generate {output_type} ({tone} tone): {request[:100]}"
        )

        # Retrieve relevant past communications from long-term memory
        past = await memory.search_long_term(request, top_k=3)
        past_context = " ".join(r.document.content for r in past) if past else ""
        if past_context:
            background_context = f"{background_context}\n\nPast context: {past_context}".strip()

        type_instructions = _TYPE_INSTRUCTIONS.get(
            output_type,
            "Generate a clear, professional communication output.",
        )

        key_points_text = (
            "\n".join(f"- {p}" for p in key_points)
            if key_points else "No specific key points provided."
        )

        prompt = llm.prompt_manager.build_inline_prompt(
            system_instruction=(
                "You are FlowSync AI, an intelligent productivity assistant. "
                "Return only valid JSON."
            ),
            user_message=_PROMPT,
            variables={
                "output_type": output_type,
                "tone": tone,
                "recipient": recipient or "team",
                "request": request,
                "context": background_context or "No additional context provided.",
                "key_points": key_points_text,
                "type_instructions": type_instructions,
            },
        )

        try:
            raw = await llm.complete(prompt, expect_json=True)
            parsed = safe_parse_dict(raw.json_data)
        except Exception as exc:
            raise AgentExecutionException(
                self.agent_type, f"LLM call failed: {exc}", cause=exc
            ) from exc

        body: str = parsed.get("body", "")
        output = CommunicationOutput(
            output_type=output_type,
            subject=parsed.get("subject", ""),
            body=body,
            tone=parsed.get("tone", tone),
            channel=parsed.get("channel", ""),
            word_count=len(body.split()),
        )

        memory.remember_assistant(
            f"Generated {output_type} ({output.word_count} words, {tone} tone)."
        )
        await memory.store_long_term(
            content=build_memory_content("communication", {
                "output_type": output_type,
                "tone": tone,
                "word_count": output.word_count,
                "request_preview": request[:100],
            }),
            metadata={"user_id": context.user_id, "project_id": context.project_id},
        )

        self._logger.info(
            "Communication generated | type=%s | tone=%s | words=%d | user=%s",
            output_type, tone, output.word_count, context.user_id,
        )

        return AgentResult.success_result(
            agent_name=self.agent_type,
            message=f"Generated {output_type} ({output.word_count} words, {tone} tone).",
            data=output.model_dump(),
        )
