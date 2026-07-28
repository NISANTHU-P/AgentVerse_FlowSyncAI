"""
memory_manager.py

Unified memory facade for agents.

Agents interact with a single MemoryManager instead of managing three
separate memory objects. The manager coordinates:
  - ConversationMemory  — turn history for the current session
  - WorkingMemory       — ephemeral scratchpad for the current run
  - BaseVectorStore     — long-term semantic memory (optional)

Responsibilities:
  - Provide a clean, unified API for all memory operations
  - Log every memory access
  - Handle graceful degradation when vector store is unavailable
  - Expose search across long-term memory
  - Summarize and compress conversation history when needed
"""

from __future__ import annotations

import logging
from typing import Any

from app.ai.memory.conversation_memory import ConversationMemory
from app.ai.memory.working_memory import WorkingMemory
from app.ai.memory.vector_store import BaseVectorStore, NullVectorStore
from app.ai.memory.memory_models import (
    ConversationTurn,
    MemoryEntry,
    MemorySummary,
    MessageRole,
    SearchResult,
    VectorDocument,
)
from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class MemoryManager:
    """
    Unified memory interface for a single agent session.

    One MemoryManager instance is created per agent run and injected
    by the Orchestrator or agent factory.

    Usage:
        mm = MemoryManager(session_id="req-abc", agent_name="goal_understanding")
        mm.remember_user("What are my tasks today?")
        mm.remember_assistant("You have 3 tasks...")
        mm.store_working("parsed_tasks", [...])
        results = await mm.search_long_term("productivity goals")
    """

    def __init__(
        self,
        session_id: str,
        agent_name: str,
        vector_store: BaseVectorStore | None = None,
        settings: AISettings | None = None,
    ) -> None:
        self._session_id = session_id
        self._agent_name = agent_name
        self._settings = settings or get_ai_settings()

        self._conversation = ConversationMemory(session_id, settings)
        self._working = WorkingMemory(agent_name, settings)
        self._vector_store: BaseVectorStore = vector_store or NullVectorStore()

        logger.debug(
            "MemoryManager created | session=%s | agent=%s",
            session_id, agent_name,
        )

    # ── Conversation Memory ───────────────────────────────────────────────────

    def remember_user(self, content: str, metadata: dict | None = None) -> ConversationTurn:
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Memory[conversation] user | session=%s", self._session_id)
        return self._conversation.add_user(content, metadata)

    def remember_assistant(self, content: str, metadata: dict | None = None) -> ConversationTurn:
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Memory[conversation] assistant | session=%s", self._session_id)
        return self._conversation.add_assistant(content, metadata)

    def remember_system(self, content: str) -> ConversationTurn:
        return self._conversation.add_system(content)

    def remember_tool_result(self, tool_name: str, result: str) -> ConversationTurn:
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Memory[conversation] tool=%s | session=%s", tool_name, self._session_id)
        return self._conversation.add_tool_result(tool_name, result)

    def get_conversation_history(self, max_turns: int | None = None) -> str:
        return self._conversation.format_for_prompt(max_turns)

    def get_conversation_messages(self) -> list[dict]:
        return self._conversation.to_messages_list()

    @property
    def conversation(self) -> ConversationMemory:
        return self._conversation

    # ── Working Memory ────────────────────────────────────────────────────────

    def store_working(
        self,
        key: str,
        value: Any,
        ttl: int | None = None,
        tags: list[str] | None = None,
    ) -> MemoryEntry:
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Memory[working] set | agent=%s | key=%s", self._agent_name, key)
        return self._working.set(key, value, ttl=ttl, tags=tags)

    def recall_working(self, key: str, default: Any = None) -> Any:
        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("Memory[working] get | agent=%s | key=%s", self._agent_name, key)
        return self._working.get(key, default)

    def has_working(self, key: str) -> bool:
        return self._working.has(key)

    def delete_working(self, key: str) -> bool:
        return self._working.delete(key)

    def working_snapshot(self) -> dict[str, Any]:
        return self._working.snapshot()

    @property
    def working(self) -> WorkingMemory:
        return self._working

    # ── Long-term / Vector Memory ─────────────────────────────────────────────

    async def store_long_term(
        self,
        content: str,
        metadata: dict | None = None,
        collection: str | None = None,
    ) -> str:
        """Embed and persist content to the vector store."""
        doc = VectorDocument(
            content=content,
            metadata={
                "session_id": self._session_id,
                "agent_name": self._agent_name,
                **(metadata or {}),
            },
            collection=collection or self._settings.chroma_collection_name,
        )
        doc_id = await self._vector_store.store(doc)
        logger.info(
            "Memory[long_term] stored | agent=%s | doc_id=%s",
            self._agent_name, doc_id,
        )
        return doc_id

    async def search_long_term(
        self,
        query: str,
        top_k: int | None = None,
        collection: str | None = None,
        filters: dict | None = None,
    ) -> list[SearchResult]:
        """Semantic search over long-term memory."""
        k = top_k or self._settings.vector_search_top_k
        logger.info(
            "Memory[long_term] search | agent=%s | query=%s | top_k=%d",
            self._agent_name, query[:80], k,
        )
        return await self._vector_store.search(
            query,
            top_k=k,
            collection=collection,
            filters=filters,
        )

    async def delete_long_term(self, document_id: str) -> bool:
        logger.info("Memory[long_term] delete | doc_id=%s", document_id)
        return await self._vector_store.delete(document_id)

    # ── Summarization ─────────────────────────────────────────────────────────

    async def summarize_conversation(self, llm_service) -> MemorySummary | None:
        """
        Compress conversation history when it exceeds the sliding window.
        Optionally persists the summary to long-term memory.
        """
        summary = await self._conversation.summarize_and_compress(llm_service)
        if summary:
            await self.store_long_term(
                content=summary.content,
                metadata={"type": "conversation_summary", "session_id": self._session_id},
            )
        return summary

    # ── Lifecycle ─────────────────────────────────────────────────────────────

    def clear_working(self) -> int:
        return self._working.clear()

    def clear_conversation(self) -> None:
        self._conversation.clear()

    def clear_all(self) -> None:
        self._working.clear()
        self._conversation.clear()
        logger.debug("MemoryManager cleared | session=%s", self._session_id)

    # ── Stats ─────────────────────────────────────────────────────────────────

    def stats(self) -> dict:
        return {
            "session_id": self._session_id,
            "agent_name": self._agent_name,
            "conversation_turns": self._conversation.turn_count,
            "working_memory_keys": self._working.size,
            "vector_store_type": type(self._vector_store).__name__,
        }

    def __repr__(self) -> str:
        return (
            f"<MemoryManager session={self._session_id!r} "
            f"agent={self._agent_name!r} "
            f"turns={self._conversation.turn_count}>"
        )
