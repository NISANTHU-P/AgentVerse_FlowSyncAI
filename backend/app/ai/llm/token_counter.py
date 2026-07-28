"""
token_counter.py

Token estimation and cost tracking for all LLM interactions.

Responsibilities:
  - Estimate token counts before sending (avoids context overflow)
  - Record actual usage from API responses
  - Accumulate per-session statistics
  - Calculate USD cost estimates

Note: Pre-send estimation uses a character-based heuristic (~4 chars/token).
      Actual counts come from the Gemini response's usage_metadata.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

_CHARS_PER_TOKEN = 4  # conservative heuristic for English text


@dataclass
class TokenUsage:
    """Token counts and cost for a single LLM call."""
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    model: str = ""
    timestamp: float = field(default_factory=time.time)

    @property
    def is_estimated(self) -> bool:
        """True when counts came from heuristic, not the API."""
        return self.model.startswith("~")


@dataclass
class SessionStats:
    """Accumulated token usage across multiple LLM calls in one session."""
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    total_cost_usd: float = 0.0
    call_count: int = 0
    calls: list[TokenUsage] = field(default_factory=list)

    def add(self, usage: TokenUsage) -> None:
        self.total_input_tokens += usage.input_tokens
        self.total_output_tokens += usage.output_tokens
        self.total_tokens += usage.total_tokens
        self.total_cost_usd += usage.estimated_cost_usd
        self.call_count += 1
        self.calls.append(usage)

    def to_dict(self) -> dict:
        return {
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_tokens": self.total_tokens,
            "total_cost_usd": round(self.total_cost_usd, 6),
            "call_count": self.call_count,
        }


class TokenCounter:
    """
    Stateless token estimator + stateful session accumulator.

    Injected into LLMService. One instance per agent run (or shared per request).
    """

    def __init__(self, settings: AISettings | None = None) -> None:
        self._settings = settings or get_ai_settings()
        self._session = SessionStats()

    # ── Estimation (pre-send) ─────────────────────────────────────────────────

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count from raw text using character heuristic."""
        return max(1, len(text) // _CHARS_PER_TOKEN)

    def estimate_prompt_tokens(self, system_prompt: str, user_prompt: str) -> int:
        """Estimate combined tokens for a system + user prompt pair."""
        combined = system_prompt + "\n" + user_prompt
        return self.estimate_tokens(combined)

    def will_exceed_context(
        self,
        prompt: str,
        reserved_output: int | None = None,
    ) -> bool:
        """Return True if the prompt would exceed the effective context window."""
        limit = self._settings.effective_max_input_tokens
        if reserved_output is not None:
            limit -= reserved_output
        return self.estimate_tokens(prompt) > limit

    # ── Recording (post-response) ─────────────────────────────────────────────

    def record_from_response(
        self,
        response,  # google.generativeai.types.GenerateContentResponse
        model: str,
    ) -> TokenUsage:
        """
        Extract actual token counts from a Gemini response and record them.
        Falls back to estimation if usage_metadata is unavailable.
        """
        usage = response.usage_metadata if hasattr(response, "usage_metadata") else None

        if usage and hasattr(usage, "prompt_token_count"):
            input_tokens = usage.prompt_token_count or 0
            output_tokens = usage.candidates_token_count or 0
        else:
            # Fallback: estimate from response text
            text = response.text if hasattr(response, "text") else ""
            input_tokens = 0
            output_tokens = self.estimate_tokens(text)
            model = f"~{model}"  # mark as estimated

        total = input_tokens + output_tokens
        cost = self._calculate_cost(input_tokens, output_tokens)

        token_usage = TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            estimated_cost_usd=cost,
            model=model,
        )
        self._session.add(token_usage)

        if self._settings.log_token_usage:
            logger.info(
                "Token usage | model=%s | in=%d | out=%d | total=%d | cost=$%.6f",
                model,
                input_tokens,
                output_tokens,
                total,
                cost,
            )

        return token_usage

    def record_manual(
        self,
        input_tokens: int,
        output_tokens: int,
        model: str,
    ) -> TokenUsage:
        """Record token counts manually (e.g., from streaming where metadata arrives late)."""
        total = input_tokens + output_tokens
        cost = self._calculate_cost(input_tokens, output_tokens)
        token_usage = TokenUsage(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            estimated_cost_usd=cost,
            model=model,
        )
        self._session.add(token_usage)
        return token_usage

    # ── Session Stats ─────────────────────────────────────────────────────────

    @property
    def session_stats(self) -> SessionStats:
        return self._session

    def reset_session(self) -> None:
        self._session = SessionStats()

    # ── Private ───────────────────────────────────────────────────────────────

    def _calculate_cost(self, input_tokens: int, output_tokens: int) -> float:
        input_cost = (input_tokens / 1_000_000) * self._settings.cost_per_million_input_tokens
        output_cost = (output_tokens / 1_000_000) * self._settings.cost_per_million_output_tokens
        return input_cost + output_cost
