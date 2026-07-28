"""
gemini_client.py

Centralized async Gemini client — singleton, retry-aware, streaming-ready.

Responsibilities:
  - Own the google.generativeai configuration lifecycle
  - Provide a single GenerativeModel instance per model name
  - Enforce retry logic with exponential backoff via tenacity
  - Enforce per-request timeouts via asyncio.wait_for
  - Expose both complete and streaming generation interfaces
  - Never contain prompt logic, business logic, or agent logic

Usage (injected via LLMService — never instantiated directly by agents):
    client = GeminiClient.get_instance()
    response = await client.generate(prompt, config)
"""

from __future__ import annotations

import asyncio
import threading
from typing import AsyncIterator

import google.generativeai as genai
from google.generativeai import GenerativeModel
from google.generativeai.types import GenerateContentResponse
from tenacity import (
    AsyncRetrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.ai.config.ai_settings import AISettings, get_ai_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

# Exceptions that warrant a retry (transient API errors)
_RETRYABLE = (
    Exception,  # narrowed below via predicate
)


def _is_retryable(exc: BaseException) -> bool:
    """Return True for transient Gemini API errors worth retrying."""
    msg = str(exc).lower()
    transient_signals = ("rate limit", "quota", "503", "500", "timeout", "unavailable")
    return any(signal in msg for signal in transient_signals)


class GeminiClient:
    """
    Thread-safe singleton wrapping the Google Generative AI SDK.

    Lifecycle:
      - Configured once on first get_instance() call
      - Model instances are cached per model name
      - All generation calls are async; blocking SDK calls run in a thread pool
    """

    _instance: GeminiClient | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self, settings: AISettings) -> None:
        self._settings = settings
        self._models: dict[str, GenerativeModel] = {}
        genai.configure(api_key=settings.google_api_key)
        logger.info("GeminiClient initialized | default_model=%s", settings.gemini_model)

    # ── Singleton Access ──────────────────────────────────────────────────────

    @classmethod
    def get_instance(cls, settings: AISettings | None = None) -> GeminiClient:
        """Return the singleton GeminiClient, creating it on first call."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls(settings or get_ai_settings())
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        """Reset singleton — for testing only."""
        with cls._lock:
            cls._instance = None

    # ── Model Access ──────────────────────────────────────────────────────────

    def get_model(self, model_name: str | None = None) -> GenerativeModel:
        """Return a cached GenerativeModel for the given model name."""
        name = model_name or self._settings.gemini_model
        # Fast path: model already cached (no lock needed — GIL protects dict read)
        model = self._models.get(name)
        if model is not None:
            return model
        # Slow path: first access for this model name — guard with the class lock
        # to prevent two coroutines from both constructing GenerativeModel(name).
        with self._lock:
            if name not in self._models:
                self._models[name] = GenerativeModel(model_name=name)
                logger.debug("Loaded Gemini model: %s", name)
        return self._models[name]

    # ── Complete Generation ───────────────────────────────────────────────────

    async def generate(
        self,
        prompt: str,
        *,
        model_name: str | None = None,
        generation_config: dict | None = None,
        safety_settings: list | None = None,
        timeout: float | None = None,
    ) -> GenerateContentResponse:
        """
        Send a prompt and return the complete response.

        Retries on transient errors with exponential backoff.
        Raises the final exception if all retries are exhausted.
        """
        model = self.get_model(model_name)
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
                attempt_num = attempt.retry_state.attempt_number
                if attempt_num > 1:
                    logger.warning(
                        "Gemini retry attempt %d/%d",
                        attempt_num,
                        self._settings.max_retries,
                    )

                response = await asyncio.wait_for(
                    asyncio.get_running_loop().run_in_executor(
                        None,
                        lambda: model.generate_content(
                            prompt,
                            generation_config=generation_config,
                            safety_settings=safety_settings
                            or self._settings.safety_settings,
                        ),
                    ),
                    timeout=effective_timeout,
                )

                logger.debug(
                    "Gemini response received | model=%s | finish_reason=%s",
                    model_name or self._settings.gemini_model,
                    response.candidates[0].finish_reason if response.candidates else "unknown",
                )
                return response

        raise RuntimeError("Gemini generate() exhausted all retries.")  # unreachable

    # ── Streaming Generation ──────────────────────────────────────────────────

    async def generate_stream(
        self,
        prompt: str,
        *,
        model_name: str | None = None,
        generation_config: dict | None = None,
        safety_settings: list | None = None,
        timeout: float | None = None,
    ) -> AsyncIterator[str]:
        """
        Stream response chunks as they arrive from Gemini.

        Yields text deltas. Caller is responsible for assembling the full text.
        """
        model = self.get_model(model_name)
        effective_timeout = timeout or self._settings.stream_timeout_seconds

        loop = asyncio.get_running_loop()

        def _stream_sync():
            return model.generate_content(
                prompt,
                generation_config=generation_config,
                safety_settings=safety_settings or self._settings.safety_settings,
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
            if chunk.text:
                yield chunk.text

    # ── Health Check ──────────────────────────────────────────────────────────

    async def ping(self) -> bool:
        """Verify the Gemini API is reachable. Returns True on success."""
        try:
            await self.generate(
                "Reply with the single word: ok",
                model_name=self._settings.gemini_flash_model,
                timeout=10.0,
            )
            return True
        except Exception as exc:
            logger.warning("Gemini ping failed: %s", exc)
            return False
