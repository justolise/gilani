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
    """
    Return the configured LLM provider adapter.

    If LLM_PROVIDER is 'fallback' (or by default when fallback keys are configured),
    assembles the resilient chain: Gemini -> Groq -> Anthropic -> OpenAI.
    """
    from api.ai.providers.anthropic import AnthropicProvider
    from api.ai.providers.fallback import FallbackChainProvider
    from api.ai.providers.gemini import GeminiProvider
    from api.ai.providers.groq import GroqProvider
    from api.ai.providers.openai import OpenAIProvider
    from api.ai.resilient_provider import ResilientLLMProvider

    provider = settings.llm_provider.lower()

    if provider == "groq" and settings.groq_api_key:
        inner = GroqProvider(api_key=settings.groq_api_key, default_model=settings.groq_model)
        return ResilientLLMProvider(inner, name="groq")

    if provider == "anthropic" and settings.anthropic_api_key:
        inner = AnthropicProvider(
            api_key=settings.anthropic_api_key, default_model=settings.anthropic_model
        )
        return ResilientLLMProvider(inner, name="anthropic")

    if provider == "openai" and settings.openai_api_key:
        inner = OpenAIProvider(api_key=settings.openai_api_key, default_model=settings.openai_model)
        return ResilientLLMProvider(inner, name="openai")

    if provider == "fallback":
        chain: list[tuple[str, LLMProvider]] = []
        if settings.gemini_api_key:
            chain.append(
                (
                    "gemini",
                    ResilientLLMProvider(
                        GeminiProvider(
                            api_key=settings.gemini_api_key, default_model=settings.gemini_model
                        ),
                        name="gemini",
                    ),
                )
            )
        if settings.groq_api_key:
            chain.append(
                (
                    "groq",
                    ResilientLLMProvider(
                        GroqProvider(
                            api_key=settings.groq_api_key, default_model=settings.groq_model
                        ),
                        name="groq",
                    ),
                )
            )
        if settings.anthropic_api_key:
            chain.append(
                (
                    "anthropic",
                    ResilientLLMProvider(
                        AnthropicProvider(
                            api_key=settings.anthropic_api_key,
                            default_model=settings.anthropic_model,
                        ),
                        name="anthropic",
                    ),
                )
            )
        if settings.openai_api_key:
            chain.append(
                (
                    "openai",
                    ResilientLLMProvider(
                        OpenAIProvider(
                            api_key=settings.openai_api_key, default_model=settings.openai_model
                        ),
                        name="openai",
                    ),
                )
            )

        if not chain:
            # Fallback to gemini even if key is empty (will raise helpful error or use in tests)
            chain.append(
                (
                    "gemini",
                    ResilientLLMProvider(
                        GeminiProvider(
                            api_key=settings.gemini_api_key or "placeholder",
                            default_model=settings.gemini_model,
                        ),
                        name="gemini",
                    ),
                )
            )

        return FallbackChainProvider(chain)

    # Default to Gemini (or resilient single provider)
    inner = GeminiProvider(
        api_key=settings.gemini_api_key,
        default_model=settings.gemini_model,
    )
    return ResilientLLMProvider(inner, name="gemini")
