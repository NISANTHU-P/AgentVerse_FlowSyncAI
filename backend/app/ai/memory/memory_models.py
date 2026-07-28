"""
memory_models.py

Pydantic data models for the memory layer.

These are the canonical data structures passed between:
  - MemoryManager
  - ConversationMemory
  - WorkingMemory
  - VectorStore

No business logic here — pure data containers.
"""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MemoryType(str, Enum):
    CONVERSATION = "conversation"
    WORKING      = "working"
    LONG_TERM    = "long_term"
    EPISODIC     = "episodic"


class MessageRole(str, Enum):
    USER      = "user"
    ASSISTANT = "assistant"
    SYSTEM    = "system"
    TOOL      = "tool"


class ConversationTurn(BaseModel):
    """A single exchange in a conversation."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: MessageRole
    content: str
    timestamp: float = Field(default_factory=time.time)
    metadata: dict[str, Any] = Field(default_factory=dict)

    model_config = {"frozen": False}


class MemoryEntry(BaseModel):
    """A single item stored in working or long-term memory."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    key: str
    value: Any
    memory_type: MemoryType = MemoryType.WORKING
    tags: list[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)
    expires_at: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return time.time() > self.expires_at

    model_config = {"frozen": False}


class VectorDocument(BaseModel):
    """A document stored in the vector store."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    content: str
    embedding: list[float] | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    collection: str = "default"
    created_at: float = Field(default_factory=time.time)

    model_config = {"frozen": False}


class SearchResult(BaseModel):
    """A single result from a vector similarity search."""
    document: VectorDocument
    score: float
    rank: int

    model_config = {"frozen": True}


class MemorySummary(BaseModel):
    """Compressed summary of a conversation or memory window."""
    content: str
    source_turn_ids: list[str] = Field(default_factory=list)
    created_at: float = Field(default_factory=time.time)
    token_count: int = 0

    model_config = {"frozen": False}
