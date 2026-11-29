"""
LLM provider factory.

Reads LLM_PROVIDER from environment and returns the matching adapter.
To add a new provider:
  1. Implement LLMProvider in api/ai/providers/<name>.py
  2. Add a branch here
  3. Set LLM_PROVIDER=<name> in .env
"""

from __future__ import annotations

from api.ai.base import LLMProvider
from api.core.config import settings


def get_llm_provider() -> LLMProvider:
    """Return the configured LLM provider adapter (env-driven, zero app-code changes)."""
    provider = settings.llm_provider.lower()

    if provider == "gemini":
        from api.ai.providers.gemini import GeminiProvider
        from api.ai.resilient_provider import ResilientLLMProvider

        inner = GeminiProvider(
            api_key=settings.gemini_api_key,
            default_model=settings.gemini_model,
        )
        return ResilientLLMProvider(inner, name="gemini")

    raise ValueError(
        f"Unknown LLM_PROVIDER={provider!r}. "
        "Supported: 'gemini'. Set LLM_PROVIDER in your .env file."
    )
