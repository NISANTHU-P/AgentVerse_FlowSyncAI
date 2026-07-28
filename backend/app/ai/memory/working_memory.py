"""
working_memory.py

Fast in-process key/value scratchpad for a single agent execution.

Responsibilities:
  - Store intermediate results, parsed data, and agent state during a run
  - Enforce TTL expiry on entries
  - Provide typed get/set with optional default values
  - Namespace entries by agent to prevent key collisions in multi-agent runs
  - Never persist to disk — this is ephemeral RAM-only storage

Lifetime: one WorkingMemory instance per agent run, discarded after cleanup().
"""

from __future__ import annotations

import time
from typing import Any, TypeVar

from app.ai.memory.memory_models import MemoryEntry, MemoryType
from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

T = TypeVar("T")


class WorkingMemory:
    """
    Ephemeral key/value store for a single agent execution.

    Usage:
        wm = WorkingMemory(agent_name="goal_understanding")
        wm.set("parsed_goal", {"title": "...", "priority": "high"})
        goal = wm.get("parsed_goal")
        wm.set("temp_data", value, ttl=60)  # expires in 60 seconds
    """

    def __init__(
        self,
        agent_name: str,
        settings: AISettings | None = None,
    ) -> None:
        self._agent_name = agent_name
        self._settings = settings or get_ai_settings()
        self._store: dict[str, MemoryEntry] = {}
        self._default_ttl = self._settings.working_memory_ttl_seconds

    # ── Write ─────────────────────────────────────────────────────────────────

    def set(
        self,
        key: str,
        value: Any,
        ttl: int | None = None,
        tags: list[str] | None = None,
    ) -> MemoryEntry:
        """
        Store a value under the given key.

        Args:
            key:   Unique identifier within this agent's namespace
            value: Any serializable value
            ttl:   Seconds until expiry (None = use default TTL)
            tags:  Optional labels for filtering
        """
        effective_ttl = ttl if ttl is not None else self._default_ttl
        expires_at = time.time() + effective_ttl if effective_ttl > 0 else None

        entry = MemoryEntry(
            key=self._namespaced(key),
            value=value,
            memory_type=MemoryType.WORKING,
            tags=tags or [],
            expires_at=expires_at,
        )
        self._store[entry.key] = entry
        logger.debug("WorkingMemory set | agent=%s | key=%s", self._agent_name, key)
        return entry

    def set_many(self, items: dict[str, Any], ttl: int | None = None) -> None:
        """Store multiple key/value pairs at once."""
        for key, value in items.items():
            self.set(key, value, ttl=ttl)

    # ── Read ──────────────────────────────────────────────────────────────────

    def get(self, key: str, default: T | None = None) -> Any | T | None:
        """
        Retrieve a value by key.

        Returns default if the key does not exist or has expired.
        Expired entries are evicted on access.
        """
        entry = self._store.get(self._namespaced(key))
        if entry is None:
            return default
        if entry.is_expired:
            del self._store[entry.key]
            logger.debug("WorkingMemory evicted expired key: %s", key)
            return default
        return entry.value

    def get_entry(self, key: str) -> MemoryEntry | None:
        """Return the full MemoryEntry (with metadata) or None."""
        entry = self._store.get(self._namespaced(key))
        if entry and entry.is_expired:
            del self._store[entry.key]
            return None
        return entry

    def has(self, key: str) -> bool:
        """Return True if the key exists and has not expired."""
        return self.get(key) is not None

    def keys(self) -> list[str]:
        """Return all non-expired keys (without namespace prefix)."""
        self._evict_expired()
        prefix = f"{self._agent_name}:"
        return [k[len(prefix):] for k in self._store if k.startswith(prefix)]

    def get_by_tag(self, tag: str) -> list[Any]:
        """Return all non-expired values that have the given tag."""
        self._evict_expired()
        return [
            e.value
            for e in self._store.values()
            if tag in e.tags and not e.is_expired
        ]

    # ── Delete ────────────────────────────────────────────────────────────────

    def delete(self, key: str) -> bool:
        """Remove a key. Returns True if it existed."""
        namespaced = self._namespaced(key)
        if namespaced in self._store:
            del self._store[namespaced]
            return True
        return False

    def clear(self) -> int:
        """Remove all entries for this agent. Returns count removed."""
        prefix = f"{self._agent_name}:"
        keys_to_remove = [k for k in self._store if k.startswith(prefix)]
        for k in keys_to_remove:
            del self._store[k]
        logger.debug("WorkingMemory cleared | agent=%s | removed=%d", self._agent_name, len(keys_to_remove))
        return len(keys_to_remove)

    # ── Stats ─────────────────────────────────────────────────────────────────

    @property
    def size(self) -> int:
        self._evict_expired()
        prefix = f"{self._agent_name}:"
        return sum(1 for k in self._store if k.startswith(prefix))

    def snapshot(self) -> dict[str, Any]:
        """Return a dict snapshot of all current non-expired values."""
        self._evict_expired()
        prefix = f"{self._agent_name}:"
        return {
            k[len(prefix):]: e.value
            for k, e in self._store.items()
            if k.startswith(prefix) and not e.is_expired
        }

    # ── Private ───────────────────────────────────────────────────────────────

    def _namespaced(self, key: str) -> str:
        return f"{self._agent_name}:{key}"

    def _evict_expired(self) -> None:
        # Avoid building an intermediate list when nothing is expired (common case)
        now = time.time()
        expired = [
            k for k, e in self._store.items()
            if e.expires_at is not None and now > e.expires_at
        ]
        for k in expired:
            del self._store[k]

    def __repr__(self) -> str:
        return f"<WorkingMemory agent={self._agent_name!r} size={self.size}>"
