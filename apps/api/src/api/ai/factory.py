"""
LLM provider factory.

Reads LLM_PROVIDER from environment and returns the matching adapter.
To add a new provider:
  1. Implement LLMProvider in api/ai/providers/<name>.py
  2. Add a branch here
  3. Set LLM_PROVIDER=<name> in .env
"""

from __future__ import annotations

import uuid

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import LLMProvider
from api.core.config import settings
from api.core.errors import AppError
from api.db.models.ai_billing import AIModelCatalog


def get_llm_provider(redis_client: Redis | None = None) -> LLMProvider:
    """
    Return the configured LLM provider adapter.

    The request-scoped Redis connection is passed to every resilient provider so
    workers coordinate circuit state through the same shared Redis deployment.
    Non-request callers may omit it and use the local fallback breaker.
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
        return ResilientLLMProvider(inner, name="groq", redis_client=redis_client)

    if provider == "anthropic" and settings.anthropic_api_key:
        inner = AnthropicProvider(
            api_key=settings.anthropic_api_key, default_model=settings.anthropic_model
        )
        return ResilientLLMProvider(inner, name="anthropic", redis_client=redis_client)

    if provider == "openai" and settings.openai_api_key:
        inner = OpenAIProvider(api_key=settings.openai_api_key, default_model=settings.openai_model)
        return ResilientLLMProvider(inner, name="openai", redis_client=redis_client)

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
                        redis_client=redis_client,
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
                        redis_client=redis_client,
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
                        redis_client=redis_client,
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
                        redis_client=redis_client,
                    ),
                )
            )

        if not chain:
            chain.append(
                (
                    "gemini",
                    ResilientLLMProvider(
                        GeminiProvider(
                            api_key=settings.gemini_api_key or "placeholder",
                            default_model=settings.gemini_model,
                        ),
                        name="gemini",
                        redis_client=redis_client,
                    ),
                )
            )

        return FallbackChainProvider(chain)

    inner = GeminiProvider(
        api_key=settings.gemini_api_key,
        default_model=settings.gemini_model,
    )
    return ResilientLLMProvider(inner, name="gemini", redis_client=redis_client)


def _provider_for_catalog_model(
    provider_key: str,
    model_key: str,
    redis_client: Redis | None,
) -> LLMProvider | None:
    from api.ai.providers.anthropic import AnthropicProvider
    from api.ai.providers.gemini import GeminiProvider
    from api.ai.providers.groq import GroqProvider
    from api.ai.providers.openai import OpenAIProvider
    from api.ai.resilient_provider import ResilientLLMProvider

    key = provider_key.lower()
    if key == "gemini" and settings.gemini_api_key:
        inner = GeminiProvider(api_key=settings.gemini_api_key, default_model=model_key)
    elif key == "groq" and settings.groq_api_key:
        inner = GroqProvider(api_key=settings.groq_api_key, default_model=model_key)
    elif key == "anthropic" and settings.anthropic_api_key:
        inner = AnthropicProvider(api_key=settings.anthropic_api_key, default_model=model_key)
    elif key == "openai" and settings.openai_api_key:
        inner = OpenAIProvider(api_key=settings.openai_api_key, default_model=model_key)
    else:
        return None
    return ResilientLLMProvider(inner, name=key, redis_client=redis_client)


async def get_task_llm_provider(
    db: AsyncSession,
    *,
    task_type: str,
    user_id: uuid.UUID,
    redis_client: Redis | None = None,
    preferred_model: str | None = None,
) -> LLMProvider:
    """Route a task through enabled, ordered model catalogue entries.

    When no catalogue entry exists, preserve the legacy configured provider. Once
    administrators enable task-specific models, only those models participate in
    the provider chain, allowing pricing and fallback policy to stay aligned.
    """
    from api.db.session import set_rls_user_context

    await set_rls_user_context(db, user_id)
    result = await db.execute(
        select(AIModelCatalog)
        .where(
            AIModelCatalog.enabled.is_(True),
            AIModelCatalog.supported_tasks.contains([task_type]),
        )
        .order_by(AIModelCatalog.routing_priority, AIModelCatalog.provider_key)
    )
    models = list(result.scalars().all())
    if not models:
        return get_llm_provider(redis_client=redis_client)

    if preferred_model:
        models.sort(
            key=lambda item: (
                item.model_key != preferred_model,
                item.routing_priority,
                item.provider_key,
            )
        )

    providers: list[tuple[str, LLMProvider]] = []
    used_providers: set[str] = set()
    for model in models:
        provider_key = model.provider_key.lower()
        if provider_key in used_providers:
            continue
        provider = _provider_for_catalog_model(
            provider_key,
            model.model_key,
            redis_client,
        )
        if provider is None:
            continue
        providers.append((provider_key, provider))
        used_providers.add(provider_key)

    if not providers:
        raise AppError(
            "AI_PROVIDER_UNAVAILABLE",
            "No configured provider is available for this learning task.",
            503,
        )
    if len(providers) == 1:
        return providers[0][1]

    from api.ai.providers.fallback import FallbackChainProvider

    return FallbackChainProvider(providers, allow_unlisted_model=False)
