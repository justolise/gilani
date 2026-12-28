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
from datetime import UTC, datetime

from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import LLMProvider
from api.core.config import settings
from api.core.errors import AppError
from api.db.models.ai_billing import AIModelCatalog, AITaskRoutingPolicy
from api.db.models.commerce import Subscription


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
    """Resolve the enabled plan/task policy and build its ordered provider chain."""
    from api.ai.providers.fallback import FallbackChainProvider
    from api.db.session import set_rls_user_context

    if not settings.ai_model_routing_enabled:
        return get_llm_provider(redis_client=redis_client)

    await set_rls_user_context(db, user_id)
    now = datetime.now(UTC)
    subscription_result = await db.execute(
        select(Subscription.plan_key)
        .where(
            Subscription.user_id == user_id,
            Subscription.status == "active",
            (Subscription.expires_at.is_(None)) | (Subscription.expires_at > now),
        )
        .order_by(Subscription.created_at.desc())
        .limit(1)
    )
    plan_key = subscription_result.scalar_one_or_none() or "free"

    policy_result = await db.execute(
        select(AITaskRoutingPolicy)
        .where(
            AITaskRoutingPolicy.task_type == task_type,
            AITaskRoutingPolicy.plan_key == plan_key,
            AITaskRoutingPolicy.enabled.is_(True),
        )
        .limit(1)
    )
    policy = policy_result.scalar_one_or_none()
    if policy is None:
        policy_result = await db.execute(
            select(AITaskRoutingPolicy)
            .where(
                AITaskRoutingPolicy.task_type == task_type,
                AITaskRoutingPolicy.plan_key == "*",
                AITaskRoutingPolicy.enabled.is_(True),
            )
            .limit(1)
        )
        policy = policy_result.scalar_one_or_none()

    if policy is None:
        raise AppError(
            "AI_ROUTING_POLICY_NOT_CONFIGURED",
            f"No enabled AI routing policy is configured for {task_type}/{plan_key}.",
            503,
        )

    ordered_model_ids = [policy.primary_model_id]
    if policy.allow_fallback:
        ordered_model_ids.extend(
            uuid.UUID(str(model_id)) for model_id in (policy.fallback_model_ids or [])
        )

    model_result = await db.execute(
        select(AIModelCatalog).where(
            AIModelCatalog.id.in_(ordered_model_ids),
            AIModelCatalog.enabled.is_(True),
            AIModelCatalog.supported_tasks.contains([task_type]),
        )
    )
    models_by_id = {model.id: model for model in model_result.scalars().all()}
    if policy.primary_model_id not in models_by_id:
        raise AppError(
            "AI_ROUTING_PRIMARY_MODEL_UNAVAILABLE",
            "The primary model in the active routing policy is disabled or unsupported.",
            503,
        )

    providers: list[tuple[str, LLMProvider]] = []
    for model_id in ordered_model_ids:
        model = models_by_id.get(model_id)
        if model is None:
            continue
        provider = _provider_for_catalog_model(
            model.provider_key,
            model.model_key,
            redis_client,
        )
        if provider is None:
            if model_id == policy.primary_model_id and not policy.allow_fallback:
                raise AppError(
                    "AI_ROUTING_PRIMARY_PROVIDER_UNAVAILABLE",
                    "The configured primary AI provider is unavailable.",
                    503,
                )
            continue
        providers.append((model.provider_key, provider))

    if not providers:
        raise AppError(
            "AI_PROVIDER_UNAVAILABLE",
            "No configured provider is available for the active routing policy.",
            503,
        )

    chain = FallbackChainProvider(
        providers,
        allow_unlisted_model=False,
        respect_order=True,
        routing_policy_version=str(policy.version),
        max_input_tokens=policy.max_input_tokens,
        max_output_tokens=policy.max_output_tokens,
        max_operation_cost_usd=policy.max_operation_cost_usd,
        max_operation_credits=policy.max_operation_credits,
        allow_fallback=policy.allow_fallback,
    )
    return chain
