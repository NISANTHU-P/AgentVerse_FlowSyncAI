"""
groq_client.py

Async Groq client — drop-in replacement for GeminiClient.
Uses the openai-compatible Groq SDK.
"""

from __future__ import annotations

import asyncio
import threading
from typing import AsyncIterator

from groq import Groq
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class GroqResponse:
    """Wraps Groq API response to match the interface LLMService expects."""

    def __init__(self, completion) -> None:
        self._completion = completion
        self.text = completion.choices[0].message.content or ""
        self.usage_metadata = _UsageMeta(
            completion.usage.prompt_tokens,
            completion.usage.completion_tokens,
        )
        self.candidates = [_Candidate()]


class _UsageMeta:
    def __init__(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_token_count = prompt_tokens
        self.candidates_token_count = completion_tokens


class _Candidate:
    finish_reason = "STOP"


class GroqClient:
    """Thread-safe singleton wrapping the Groq SDK."""

    _instance: GroqClient | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self, settings: AISettings) -> None:
        self._settings = settings
        self._client = Groq(api_key=settings.google_api_key)  # reuses same env key field
        logger.info("GroqClient initialized | model=%s", settings.gemini_model)

    @classmethod
    def get_instance(cls, settings: AISettings | None = None) -> GroqClient:
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(settings or get_ai_settings())
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        with cls._lock:
            cls._instance = None

    async def generate(
        self,
        prompt: str,
        *,
        model_name: str | None = None,
        generation_config: dict | None = None,
        safety_settings: list | None = None,
        timeout: float | None = None,
    ) -> GroqResponse:
        model = model_name or self._settings.gemini_model
        gen_cfg = generation_config or {}
        effective_timeout = timeout or self._settings.request_timeout_seconds

        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type(Exception),
            stop=stop_after_attempt(self._settings.max_retries),
            wait=wait_exponential(
                multiplier=self._settings.retry_backoff_multiplier,
                min=self._settings.retry_delay_seconds,
                max=30.0,
            ),
            reraise=True,
        ):
            with attempt:
                if attempt.retry_state.attempt_number > 1:
                    logger.warning("Groq retry attempt %d/%d", attempt.retry_state.attempt_number, self._settings.max_retries)

                def _call():
                    return self._client.chat.completions.create(
                        model=model,
                        messages=[{"role": "user", "content": prompt}],
                        temperature=gen_cfg.get("temperature", self._settings.default_temperature),
                        max_tokens=gen_cfg.get("max_output_tokens", self._settings.max_output_tokens),
                        top_p=gen_cfg.get("top_p", self._settings.top_p),
                    )

                completion = await asyncio.wait_for(
                    asyncio.get_running_loop().run_in_executor(None, _call),
                    timeout=effective_timeout,
                )
                return GroqResponse(completion)

        raise RuntimeError("GroqClient generate() exhausted all retries.")

    async def generate_stream(
        self,
        prompt: str,
        *,
        model_name: str | None = None,
        generation_config: dict | None = None,
        safety_settings: list | None = None,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        model = model_name or self._settings.gemini_model
        gen_cfg = generation_config or {}
        effective_timeout = timeout or self._settings.stream_timeout_seconds

        loop = asyncio.get_running_loop()

        def _stream_sync():
            return self._client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=gen_cfg.get("temperature", self._settings.default_temperature),
                max_tokens=gen_cfg.get("max_output_tokens", self._settings.max_output_tokens),
                stream=True,
            )

        stream = await asyncio.wait_for(
            loop.run_in_executor(None, _stream_sync),
            timeout=effective_timeout,
        )

        def _next_chunk(it):
            try:
                return next(it)
            except StopIteration:
                return None

        while True:
            chunk = await loop.run_in_executor(None, _next_chunk, stream)
            if chunk is None:
                break
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                yield delta

    async def ping(self) -> bool:
        try:
            await self.generate("Reply with the single word: ok", timeout=10.0)
            return True
        except Exception as exc:
            logger.warning("Groq ping failed: %s", exc)
            return False
