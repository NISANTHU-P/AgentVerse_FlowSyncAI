"""
llm_service.py

Central LLM interaction service — the only layer that talks to GeminiClient.

Responsibilities:
  - Accept RenderedPrompt or raw strings
  - Apply generation config (temperature, max_tokens, model selection)
  - Parse and validate structured JSON responses
  - Count tokens and record usage
  - Log every request and response
  - Expose streaming interface

Agents and tools NEVER call GeminiClient directly — they use LLMService.
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, AsyncIterator

from google.generativeai import GenerationConfig

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.ai.llm.gemini_client import GeminiClient
from app.ai.llm.prompt_manager import PromptManager, RenderedPrompt
from app.ai.llm.token_counter import TokenCounter, TokenUsage
from app.core.logging import get_logger

logger = get_logger(__name__)

# Regex to extract JSON from markdown code fences
_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)


class LLMResponse:
    """Structured envelope for every LLM response."""

    __slots__ = (
        "text",
        "json_data",
        "token_usage",
        "model",
        "latency_ms",
        "is_truncated",
    )

    def __init__(
        self,
        text: str,
        token_usage: TokenUsage,
        model: str,
        latency_ms: float,
        json_data: Any = None,
        is_truncated: bool = False,
    ) -> None:
        self.text = text
        self.json_data = json_data
        self.token_usage = token_usage
        self.model = model
        self.latency_ms = latency_ms
        self.is_truncated = is_truncated

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "json_data": self.json_data,
            "model": self.model,
            "latency_ms": round(self.latency_ms, 2),
            "tokens": {
                "input": self.token_usage.input_tokens,
                "output": self.token_usage.output_tokens,
                "total": self.token_usage.total_tokens,
                "cost_usd": round(self.token_usage.estimated_cost_usd, 6),
            },
        }


class LLMService:
    """
    High-level async LLM service.

    Injected into agents via dependency injection.
    One instance per agent run is recommended (shares a TokenCounter session).
    """

    def __init__(
        self,
        client: GeminiClient | None = None,
        prompt_manager: PromptManager | None = None,
        token_counter: TokenCounter | None = None,
        settings: AISettings | None = None,
    ) -> None:
        self._settings = settings or get_ai_settings()
        self._client = client or GeminiClient.get_instance()
        self._prompt_manager = prompt_manager or PromptManager()
        self._token_counter = token_counter or TokenCounter(self._settings)

    # ── Properties ────────────────────────────────────────────────────────────

    @property
    def prompt_manager(self) -> PromptManager:
        return self._prompt_manager

    @property
    def token_counter(self) -> TokenCounter:
        return self._token_counter

    # ── Core Generation ───────────────────────────────────────────────────────

    async def complete(
        self,
        prompt: RenderedPrompt | str,
        *,
        temperature: float | None = None,
        max_tokens: int | None = None,
        model: str | None = None,
        expect_json: bool = False,
        timeout: float | None = None,
    ) -> LLMResponse:
        """
        Send a prompt and return a structured LLMResponse.

        Args:
            prompt:       RenderedPrompt (preferred) or raw string
            temperature:  Override default temperature
            max_tokens:   Override default max output tokens
            model:        Override default model name
            expect_json:  If True, attempt to parse response as JSON
            timeout:      Per-request timeout in seconds
        """
        full_prompt, model_name = self._prepare(prompt, model)
        gen_config = self._build_generation_config(temperature, max_tokens)

        if self._settings.log_prompts:
            logger.debug("LLM prompt:\n%s", full_prompt[:500])

        start = time.perf_counter()
        response = await self._client.generate(
            full_prompt,
            model_name=model_name,
            generation_config=gen_config,
            timeout=timeout,
        )
        latency_ms = (time.perf_counter() - start) * 1000

        text = response.text if hasattr(response, "text") else ""
        token_usage = self._token_counter.record_from_response(response, model_name)

        if self._settings.log_responses:
            logger.debug("LLM response (%.0fms):\n%s", latency_ms, text[:500])

        logger.info(
            "LLM complete | model=%s | in=%d | out=%d | latency=%.0fms",
            model_name,
            token_usage.input_tokens,
            token_usage.output_tokens,
            latency_ms,
        )

        json_data = self._parse_json(text) if expect_json else None
        is_truncated = self._check_truncation(response)

        return LLMResponse(
            text=text,
            json_data=json_data,
            token_usage=token_usage,
            model=model_name,
            latency_ms=latency_ms,
            is_truncated=is_truncated,
        )

    async def complete_json(
        self,
        prompt: RenderedPrompt | str,
        *,
        temperature: float | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ) -> Any:
        """
        Convenience wrapper — sends prompt and returns parsed JSON data.
        Raises ValueError if the response cannot be parsed as JSON.
        """
        response = await self.complete(
            prompt,
            temperature=temperature or self._settings.low_temperature,
            model=model,
            expect_json=True,
            timeout=timeout,
        )
        if response.json_data is None:
            raise ValueError(
                f"LLM did not return valid JSON. Raw response: {response.text[:200]}"
            )
        return response.json_data

    async def complete_agent(
        self,
        agent_name: str,
        variables: dict,
        *,
        temperature: float | None = None,
        model: str | None = None,
        expect_json: bool = False,
        version: str | None = None,
    ) -> LLMResponse:
        """
        Build an agent prompt from template and complete it in one call.
        The primary method agents should use.
        """
        prompt = self._prompt_manager.build_agent_prompt(
            agent_name, variables, version=version
        )
        return await self.complete(
            prompt,
            temperature=temperature,
            model=model,
            expect_json=expect_json,
        )

    # ── Streaming ─────────────────────────────────────────────────────────────

    async def stream(
        self,
        prompt: RenderedPrompt | str,
        *,
        temperature: float | None = None,
        model: str | None = None,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        """
        Stream response chunks. Yields text deltas as they arrive.
        Token counting is approximate for streaming (no usage_metadata mid-stream).
        """
        full_prompt, model_name = self._prepare(prompt, model)
        gen_config = self._build_generation_config(temperature, None)

        logger.info("LLM stream start | model=%s", model_name)
        total_output = 0

        async for chunk in self._client.generate_stream(
            full_prompt,
            model_name=model_name,
            generation_config=gen_config,
            timeout=timeout,
        ):
            total_output += len(chunk)
            yield chunk

        # Record approximate usage after stream completes
        estimated_out = total_output // 4
        estimated_in = self._token_counter.estimate_tokens(full_prompt)
        self._token_counter.record_manual(estimated_in, estimated_out, f"~{model_name}")
        logger.info("LLM stream complete | model=%s | ~out_tokens=%d", model_name, estimated_out)

    # ── Utility ───────────────────────────────────────────────────────────────

    def estimate_tokens(self, text: str) -> int:
        return self._token_counter.estimate_tokens(text)

    def will_exceed_context(self, prompt: str) -> bool:
        return self._token_counter.will_exceed_context(prompt)

    # ── Private ───────────────────────────────────────────────────────────────

    def _prepare(
        self, prompt: RenderedPrompt | str, model: str | None
    ) -> tuple[str, str]:
        """Resolve prompt to string and determine model name."""
        if isinstance(prompt, RenderedPrompt):
            full_prompt = prompt.combined
        else:
            full_prompt = prompt
        model_name = model or self._settings.gemini_model
        return full_prompt, model_name

    def _build_generation_config(
        self, temperature: float | None, max_tokens: int | None
    ) -> dict:
        return {
            "temperature": temperature if temperature is not None else self._settings.default_temperature,
            "max_output_tokens": max_tokens or self._settings.max_output_tokens,
            "top_p": self._settings.top_p,
            "top_k": self._settings.top_k,
        }

    def _parse_json(self, text: str) -> Any | None:
        """Extract and parse JSON from LLM response text."""
        # Try direct parse first
        try:
            return json.loads(text.strip())
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code fence
        match = _JSON_FENCE_RE.search(text)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass

        logger.warning("Could not parse JSON from LLM response: %s", text[:200])
        return None

    def _check_truncation(self, response) -> bool:
        """Return True if the response was cut off due to token limits."""
        try:
            finish_reason = response.candidates[0].finish_reason
            return str(finish_reason) in {"MAX_TOKENS", "2"}
        except (AttributeError, IndexError):
            return False
