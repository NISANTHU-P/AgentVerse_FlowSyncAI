"""
conversation_memory.py

Manages the conversation turn history for a single agent session.

Responsibilities:
  - Store user/assistant/system/tool turns in order
  - Enforce a sliding window (max N turns in RAM)
  - Summarize older turns via LLM when the window is full
  - Format history for injection into prompts
  - Persist summaries to the vector store for long-term recall

This is a stateful, per-session object — one instance per agent run.
"""

from __future__ import annotations

from app.ai.memory.memory_models import (
    ConversationTurn,
    MemorySummary,
    MessageRole,
)
from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class ConversationMemory:
    """
    Sliding-window conversation history with LLM-based summarization.

    Usage:
        memory = ConversationMemory(session_id="abc123")
        memory.add_user("What tasks do I have today?")
        memory.add_assistant("You have 3 tasks: ...")
        history = memory.format_for_prompt()
    """

    def __init__(
        self,
        session_id: str,
        settings: AISettings | None = None,
    ) -> None:
        self._session_id = session_id
        self._settings = settings or get_ai_settings()
        self._turns: list[ConversationTurn] = []
        self._summaries: list[MemorySummary] = []
        self._limit = self._settings.conversation_memory_limit

    # ── Adding Turns ──────────────────────────────────────────────────────────

    def add_turn(self, role: MessageRole, content: str, metadata: dict | None = None) -> ConversationTurn:
        turn = ConversationTurn(role=role, content=content, metadata=metadata or {})
        self._turns.append(turn)
        logger.debug(
            "ConversationMemory | session=%s | role=%s | turns=%d",
            self._session_id, role.value, len(self._turns),
        )
        return turn

    def add_user(self, content: str, metadata: dict | None = None) -> ConversationTurn:
        return self.add_turn(MessageRole.USER, content, metadata)

    def add_assistant(self, content: str, metadata: dict | None = None) -> ConversationTurn:
        return self.add_turn(MessageRole.ASSISTANT, content, metadata)

    def add_system(self, content: str, metadata: dict | None = None) -> ConversationTurn:
        return self.add_turn(MessageRole.SYSTEM, content, metadata)

    def add_tool_result(self, tool_name: str, result: str) -> ConversationTurn:
        return self.add_turn(
            MessageRole.TOOL,
            result,
            metadata={"tool_name": tool_name},
        )

    # ── Reading ───────────────────────────────────────────────────────────────

    @property
    def turns(self) -> list[ConversationTurn]:
        """Read-only view of all turns. Do not mutate the returned list."""
        return self._turns

    @property
    def recent_turns(self) -> list[ConversationTurn]:
        """Return the most recent N turns within the sliding window."""
        return self._turns[-self._limit:]

    @property
    def turn_count(self) -> int:
        return len(self._turns)

    def get_last_user_message(self) -> str | None:
        for turn in reversed(self._turns):
            if turn.role == MessageRole.USER:
                return turn.content
        return None

    def get_last_assistant_message(self) -> str | None:
        for turn in reversed(self._turns):
            if turn.role == MessageRole.ASSISTANT:
                return turn.content
        return None

    # ── Formatting ────────────────────────────────────────────────────────────

    def format_for_prompt(self, max_turns: int | None = None) -> str:
        """
        Format conversation history as a string for prompt injection.

        Returns summaries (if any) followed by recent turns.
        """
        parts: list[str] = []

        if self._summaries:
            summary_text = "\n".join(s.content for s in self._summaries)
            parts.append(f"[Conversation Summary]\n{summary_text}")

        limit = max_turns or self._limit
        recent = self._turns[-limit:]
        for turn in recent:
            prefix = turn.role.value.upper()
            parts.append(f"{prefix}: {turn.content}")

        return "\n\n".join(parts)

    def to_messages_list(self) -> list[dict]:
        """Return turns as a list of {role, content} dicts (LangChain-compatible)."""
        return [
            {"role": t.role.value, "content": t.content}
            for t in self.recent_turns
        ]

    # ── Summarization ─────────────────────────────────────────────────────────

    async def summarize_and_compress(self, llm_service) -> MemorySummary | None:
        """
        Summarize turns that fall outside the sliding window using the LLM.
        Older turns are replaced with a compact summary.

        Args:
            llm_service: LLMService instance (injected to avoid circular imports)

        Returns:
            MemorySummary if summarization occurred, None if not needed.
        """
        if len(self._turns) <= self._limit:
            return None

        overflow = self._turns[: -self._limit]
        overflow_text = "\n".join(
            f"{t.role.value.upper()}: {t.content}" for t in overflow
        )

        prompt = (
            "Summarize the following conversation history concisely, "
            "preserving key facts, decisions, and context:\n\n"
            f"{overflow_text}\n\nSummary:"
        )

        response = await llm_service.complete(
            prompt,
            temperature=self._settings.low_temperature,
            model=self._settings.gemini_flash_model,
        )

        summary = MemorySummary(
            content=response.text.strip(),
            source_turn_ids=[t.id for t in overflow],
            token_count=response.token_usage.total_tokens,
        )
        self._summaries.append(summary)
        self._turns = self._turns[-self._limit:]

        logger.info(
            "ConversationMemory summarized | session=%s | compressed=%d turns",
            self._session_id, len(overflow),
        )
        return summary

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def clear(self) -> None:
        self._turns.clear()
        self._summaries.clear()
        logger.debug("ConversationMemory cleared | session=%s", self._session_id)

    def __len__(self) -> int:
        return len(self._turns)

    def __repr__(self) -> str:
        return f"<ConversationMemory session={self._session_id!r} turns={len(self._turns)}>"
