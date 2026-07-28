"""
prompt_loader.py

Filesystem-based prompt template loader with in-memory caching.

Responsibilities:
  - Discover and load .txt / .md prompt files from the prompts directory
  - Cache loaded templates with configurable TTL
  - Support versioned prompts (filename convention: name.v2.txt)
  - Provide raw template strings to PromptManager for variable substitution

Directory convention:
  app/ai/prompts/
    system/      — system-level instructions (injected as system_instruction)
    agent/       — per-agent prompt templates
    workflow/    — multi-step workflow prompts

File naming:
  goal_understanding.txt          → key: "goal_understanding"
  task_decomposition.v2.txt       → key: "task_decomposition", version: "v2"
"""

from __future__ import annotations

import time
from pathlib import Path

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class _CacheEntry:
    __slots__ = ("content", "expires_at")

    def __init__(self, content: str, ttl: int) -> None:
        self.content = content
        self.expires_at = time.monotonic() + ttl


class PromptLoader:
    """
    Loads prompt templates from disk with TTL-based caching.

    One instance is shared across the application (injected into PromptManager).
    """

    _SUPPORTED_EXTENSIONS = {".txt", ".md"}

    def __init__(self, settings: AISettings | None = None) -> None:
        self._settings = settings or get_ai_settings()
        self._cache: dict[str, _CacheEntry] = {}
        self._base_dir = Path(self._settings.prompts_dir)

    # ── Public API ────────────────────────────────────────────────────────────

    def load(self, category: str, name: str, version: str | None = None) -> str:
        """
        Load a prompt template by category, name, and optional version.

        Args:
            category: Subdirectory — "system", "agent", or "workflow"
            name:     Template name without extension (e.g., "goal_understanding")
            version:  Optional version suffix (e.g., "v2" → loads name.v2.txt)

        Returns:
            Raw template string.

        Raises:
            FileNotFoundError: If no matching template file exists.
        """
        cache_key = f"{category}/{name}" + (f".{version}" if version else "")

        # Cache hit
        entry = self._cache.get(cache_key)
        if entry and time.monotonic() < entry.expires_at:
            logger.debug("Prompt cache hit: %s", cache_key)
            return entry.content

        # Load from disk
        content = self._load_from_disk(category, name, version)
        self._cache[cache_key] = _CacheEntry(content, self._settings.prompt_cache_ttl_seconds)
        logger.debug("Prompt loaded from disk: %s", cache_key)
        return content

    def load_system(self, name: str, version: str | None = None) -> str:
        return self.load("system", name, version)

    def load_agent(self, name: str, version: str | None = None) -> str:
        return self.load("agent", name, version)

    def load_workflow(self, name: str, version: str | None = None) -> str:
        return self.load("workflow", name, version)

    def exists(self, category: str, name: str, version: str | None = None) -> bool:
        """Return True if a template is cached or its file exists on disk."""
        cache_key = f"{category}/{name}" + (f".{version}" if version else "")
        entry = self._cache.get(cache_key)
        if entry and time.monotonic() < entry.expires_at:
            return True
        try:
            self._resolve_path(category, name, version)
            return True
        except FileNotFoundError:
            return False

    def list_available(self, category: str) -> list[str]:
        """Return all template names available in a category directory."""
        directory = self._base_dir / category
        if not directory.exists():
            return []
        return [
            p.stem.split(".")[0]
            for p in directory.iterdir()
            if p.suffix in self._SUPPORTED_EXTENSIONS
        ]

    def invalidate(self, category: str, name: str, version: str | None = None) -> None:
        """Remove a specific entry from the cache."""
        cache_key = f"{category}/{name}" + (f".{version}" if version else "")
        self._cache.pop(cache_key, None)

    def clear_cache(self) -> None:
        """Evict all cached templates."""
        self._cache.clear()
        logger.debug("Prompt cache cleared.")

    # ── Private ───────────────────────────────────────────────────────────────

    def _load_from_disk(
        self, category: str, name: str, version: str | None
    ) -> str:
        path = self._resolve_path(category, name, version)
        content = path.read_text(encoding="utf-8").strip()
        if not content:
            raise ValueError(f"Prompt template is empty: {path}")
        return content

    def _resolve_path(
        self, category: str, name: str, version: str | None
    ) -> Path:
        """Find the first matching file for the given key."""
        directory = self._base_dir / category
        stem = f"{name}.{version}" if version else name

        for ext in self._SUPPORTED_EXTENSIONS:
            candidate = directory / f"{stem}{ext}"
            if candidate.exists():
                return candidate

        raise FileNotFoundError(
            f"Prompt template not found: {category}/{stem}[.txt|.md] "
            f"(searched in {directory.resolve()})"
        )
