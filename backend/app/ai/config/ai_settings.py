"""
ai_settings.py

Dedicated configuration for the AI Infrastructure Layer.

Loaded once via lru_cache and injected wherever needed.
All values are overridable via environment variables — no hardcoded secrets.
"""

from __future__ import annotations

from functools import lru_cache, cached_property
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class AISettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Gemini Model ──────────────────────────────────────────────────────────
    google_api_key: str = Field(..., description="Google Gemini API key")
    gemini_model: str = Field(default="gemini-1.5-pro")
    gemini_flash_model: str = Field(default="gemini-1.5-flash")  # cheaper/faster

    # ── Generation Parameters ─────────────────────────────────────────────────
    default_temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    low_temperature: float = Field(default=0.2, ge=0.0, le=2.0)   # factual tasks
    high_temperature: float = Field(default=1.0, ge=0.0, le=2.0)  # creative tasks
    max_output_tokens: int = Field(default=8192, ge=1)
    top_p: float = Field(default=0.95, ge=0.0, le=1.0)
    top_k: int = Field(default=40, ge=1)

    # ── Reliability ───────────────────────────────────────────────────────────
    max_retries: int = Field(default=3, ge=1, le=10)
    retry_delay_seconds: float = Field(default=1.0, ge=0.1)
    retry_backoff_multiplier: float = Field(default=2.0, ge=1.0)
    request_timeout_seconds: float = Field(default=60.0, ge=5.0)
    stream_timeout_seconds: float = Field(default=120.0, ge=10.0)

    # ── Safety Settings ───────────────────────────────────────────────────────
    # BLOCK_NONE | BLOCK_LOW_AND_ABOVE | BLOCK_MEDIUM_AND_ABOVE | BLOCK_ONLY_HIGH
    safety_harassment: str = Field(default="BLOCK_MEDIUM_AND_ABOVE")
    safety_hate_speech: str = Field(default="BLOCK_MEDIUM_AND_ABOVE")
    safety_sexually_explicit: str = Field(default="BLOCK_MEDIUM_AND_ABOVE")
    safety_dangerous_content: str = Field(default="BLOCK_MEDIUM_AND_ABOVE")

    # ── Token Budget ──────────────────────────────────────────────────────────
    # gemini-1.5-pro context window: 2M tokens
    max_context_tokens: int = Field(default=1_000_000)
    # Reserve for output — never fill the entire context with input
    reserved_output_tokens: int = Field(default=8192)

    # ── Memory ────────────────────────────────────────────────────────────────
    conversation_memory_limit: int = Field(default=20)   # max turns kept in RAM
    working_memory_ttl_seconds: int = Field(default=3600)  # 1 hour
    vector_search_top_k: int = Field(default=5)
    chroma_db_path: str = Field(default="./chroma_store")
    chroma_collection_name: str = Field(default="flowsync_memory")

    # ── Prompt Cache ──────────────────────────────────────────────────────────
    prompt_cache_ttl_seconds: int = Field(default=300)  # 5 minutes
    prompts_dir: str = Field(default="app/ai/prompts")

    # ── Cost Estimation (USD per 1M tokens — approximate) ─────────────────────
    cost_per_million_input_tokens: float = Field(default=3.50)
    cost_per_million_output_tokens: float = Field(default=10.50)

    # ── Logging ───────────────────────────────────────────────────────────────
    log_prompts: bool = Field(default=False)   # set True in dev only
    log_responses: bool = Field(default=False)
    log_token_usage: bool = Field(default=True)
    environment: str = Field(default="development")

    @field_validator("log_prompts", "log_responses", mode="before")
    @classmethod
    def _block_logging_in_production(cls, v: bool, info) -> bool:
        # info.data is populated for fields validated after 'environment'.
        # We re-read the env var directly to avoid field-ordering dependency.
        import os
        env = os.environ.get("ENVIRONMENT", "development").lower()
        if env in {"production", "staging"} and v:
            return False
        return v

    @field_validator("gemini_model", "gemini_flash_model")
    @classmethod
    def validate_model_name(cls, v: str) -> str:
        if not v.startswith("gemini"):
            raise ValueError(f"Model name must start with 'gemini', got: {v!r}")
        return v

    @cached_property
    def safety_settings(self) -> list[dict]:
        """Return Gemini-compatible safety settings list. Computed once and cached."""
        from google.generativeai.types import HarmCategory, HarmBlockThreshold

        _map = {
            "BLOCK_NONE": HarmBlockThreshold.BLOCK_NONE,
            "BLOCK_LOW_AND_ABOVE": HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
            "BLOCK_MEDIUM_AND_ABOVE": HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            "BLOCK_ONLY_HIGH": HarmBlockThreshold.BLOCK_ONLY_HIGH,
        }
        return [
            {
                "category": HarmCategory.HARM_CATEGORY_HARASSMENT,
                "threshold": _map[self.safety_harassment],
            },
            {
                "category": HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                "threshold": _map[self.safety_hate_speech],
            },
            {
                "category": HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                "threshold": _map[self.safety_sexually_explicit],
            },
            {
                "category": HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                "threshold": _map[self.safety_dangerous_content],
            },
        ]

    @property
    def effective_max_input_tokens(self) -> int:
        return self.max_context_tokens - self.reserved_output_tokens


@lru_cache(maxsize=1)
def get_ai_settings() -> AISettings:
    """Return a cached singleton AISettings instance."""
    return AISettings()
