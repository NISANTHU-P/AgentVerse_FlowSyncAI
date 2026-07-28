"""
agent_memory.py

Abstract memory interface for the FlowSync AI agent framework.

Design principles:
  - Pure abstract base class — zero implementation, zero dependencies.
  - Every memory backend (ChromaDB, Redis, in-memory) implements this
    interface identically, making backends swappable without touching
    any agent code.
  - MemoryEntry is the standardized unit of storage — agents never
    interact with raw vectors or raw dicts.
  - search() returns ranked results so agents can use top-k retrieval
    without knowing the underlying similarity algorithm.

Current planned backend: ChromaDB (Phase 5).
This interface will be implemented in:
  app/agents/memory/chroma_memory.py
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
from typing import Any
from pydantic import BaseModel, Field


def _utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)


class MemoryEntry(BaseModel):
    """
    Standardized unit of memory storage.

    id         — Unique identifier for this memory entry (used for retrieval/deletion)
    agent_name — Which agent created this memory
    user_id    — Owner of this memory (all memory is user-scoped)
    content    — The text content to be embedded and stored
    metadata   — Arbitrary key-value pairs for filtering (e.g., project_id, task_id)
    created_at — When this memory was stored
    """
    id: str
    agent_name: str
    user_id: str
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utc_now)


class MemorySearchResult(BaseModel):
    """
    A single result from a memory search query.

    entry      — The matched MemoryEntry
    score      — Similarity score (higher = more relevant, range depends on backend)
    distance   — Raw vector distance (lower = more similar, for debugging)
    """
    entry: MemoryEntry
    score: float
    distance: float


class BaseAgentMemory(ABC):
    """
    Abstract memory interface that every memory backend must implement.

    Agents interact only with this interface — never with ChromaDB,
    Redis, or any other backend directly. This enforces the Dependency
    Inversion Principle across the entire agent layer.

    Usage pattern in an agent:
        memory: BaseAgentMemory = ChromaAgentMemory(collection="flowsync")
        await memory.save(entry)
        results = await memory.search(query="deadline risk", user_id=uid, top_k=5)
    """

    @abstractmethod
    async def save(self, entry: MemoryEntry) -> str:
        """
        Persist a memory entry.
        Returns the stored entry's id.
        Raises AgentMemoryException on failure.
        """
        ...

    @abstractmethod
    async def retrieve(self, entry_id: str, user_id: str) -> MemoryEntry | None:
        """
        Retrieve a specific memory entry by its id.
        Returns None if not found.
        user_id is required to enforce memory isolation between users.
        Raises AgentMemoryException on backend failure.
        """
        ...

    @abstractmethod
    async def delete(self, entry_id: str, user_id: str) -> bool:
        """
        Delete a memory entry by id.
        Returns True if deleted, False if not found.
        user_id is required to prevent cross-user deletion.
        Raises AgentMemoryException on backend failure.
        """
        ...

    @abstractmethod
    async def clear(self, user_id: str, agent_name: str | None = None) -> int:
        """
        Delete all memory entries for a user.
        If agent_name is provided, only clear entries from that agent.
        Returns the number of entries deleted.
        Raises AgentMemoryException on backend failure.
        """
        ...

    @abstractmethod
    async def search(
        self,
        query: str,
        user_id: str,
        top_k: int = 5,
        agent_name: str | None = None,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[MemorySearchResult]:
        """
        Semantic similarity search over stored memory entries.

        query           — Natural language query to embed and search
        user_id         — Scope search to this user's memory only
        top_k           — Maximum number of results to return
        agent_name      — Optional: restrict to a specific agent's memories
        metadata_filter — Optional: key-value filter applied before similarity search

        Returns results ordered by descending relevance score.
        Raises AgentMemoryException on backend failure.
        """
        ...
