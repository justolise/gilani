"""
AI-assisted Session Thread Title & Header Generation.

Generates concise, focused 3-5 word titles for study session threads based on
the student's initial question or topic prompt, with fast heuristic fallbacks.
"""

from __future__ import annotations

import logging
import re
import time
import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from api.ai.base import ChatMessage, get_provider_models
from api.ai.factory import get_llm_provider, get_task_llm_provider
from api.db.session import set_rls_user_context

logger = logging.getLogger(__name__)

FALLBACK_DEFAULT_TITLE = "Study Session"
MAX_TITLE_LENGTH = 80

# Regex to strip quotes, brackets, asterisks, hashtags from start/end of title
# Uses unicode escape sequences to avoid ambiguous characters (RUF001).
_STRIP_QUOTES = re.compile(
    r"^[\u2018\u2019\u201c\u201d\"'#*\s]+|[\u2018\u2019\u201c\u201d\"'#*\s]+$"
)

_TITLE_SYSTEM_PROMPT = (
    "You are an academic topic title generator for a student study session. "
    "Given the student's initial question or message, generate a clear, "
    "concise 3 to 5 word topic title. "
    "Return ONLY the plain title words. Do NOT include quotes, prefixes "
    "like 'Title:' or markdown formatting."
)


def extract_fallback_title(prompt: str) -> str:
    """Extract a clean 3-5 word snippet as a title if AI generation is skipped or fails."""
    clean = re.sub(r"<[^>]+>", "", prompt)
    clean = re.sub(r"\[[^\]]+\]", "", clean)
    clean = clean.replace("\n", " ").strip()
    words = clean.split()
    if not words:
        return FALLBACK_DEFAULT_TITLE

    candidate = " ".join(words[:5])
    if len(candidate) > 50:
        candidate = candidate[:47] + "…"
    return candidate or FALLBACK_DEFAULT_TITLE


def clean_generated_title(raw_title: str) -> str:
    """Sanitize and strip quotes, markdown headers, and prefixes from generated title."""
    title = raw_title.strip()
    # Strip quotes, brackets, asterisks, hashtags from boundaries
    title = _STRIP_QUOTES.sub("", title).strip()
    # Strip common prefixes
    title = re.sub(r"^(title|topic|session|study session):\s*", "", title, flags=re.IGNORECASE)
    # Strip trailing punctuation
    title = re.sub(r"[.?!]+$", "", title)
    return title.strip()[:MAX_TITLE_LENGTH]


async def generate_thread_title(
    prompt: str,
    model: str = "gemini-2.5-flash",
    redis_client: Redis | None = None,
    db: AsyncSession | None = None,
    user_id: uuid.UUID | None = None,
) -> str:
    """
    Generate an AI-assisted 3-5 word topic title for the conversation.
    Falls back gracefully to text extraction if generation encounters any errors.
    """
    cleaned_prompt = prompt.strip()[:400]
    if not cleaned_prompt:
        return FALLBACK_DEFAULT_TITLE

    provider = None
    provider_call_started = False
    operation_id = uuid.uuid4()
    credit_reservation = None
    provider_usage: dict[str, object] | None = None
    provider_total_tokens = 0
    provider_started_at = time.perf_counter()

    async def persist_usage(status: str, error_code: str | None = None) -> None:
        if db is None or user_id is None or provider is None or not provider_call_started:
            return
        from api.services.ai_usage_service import AIUsageService

        await set_rls_user_context(db, user_id)
        usage_service = AIUsageService(db)
        attempts = getattr(provider, "attempt_records", None)
        if isinstance(attempts, list) and attempts:
            await usage_service.record_provider_attempts(
                operation_id=operation_id,
                user_id=user_id,
                task_type="thread_title",
                attempts=attempts,
                routing_policy_version=getattr(provider, "routing_policy_version", None),
            )
        else:
            await usage_service.record_provider_call(
                operation_id=operation_id,
                provider_call_index=0,
                user_id=user_id,
                task_type="thread_title",
                provider_key=getattr(provider, "provider_name", None) or "gemini",
                model_key=provider_model,
                raw_usage=provider_usage,
                fallback_total_tokens=provider_total_tokens,
                status=status,
                latency_ms=int((time.perf_counter() - provider_started_at) * 1000),
                error_code=error_code,
            )
        await db.commit()

    try:
        if db is not None and user_id is not None:
            provider = await get_task_llm_provider(
                db,
                task_type="thread_title",
                user_id=user_id,
                redis_client=redis_client,
                preferred_model=model,
            )
        else:
            provider = get_llm_provider(redis_client=redis_client)
        provider_model = getattr(provider, "resolved_model", None) or model
        if db is not None and user_id is not None:
            from api.services.ai_credit_billing_service import AICreditBillingService

            credit_reservation = await AICreditBillingService(db).reserve(
                user_id=user_id,
                operation_id=operation_id,
                task_type="thread_title",
                provider_key=getattr(provider, "provider_name", None) or "gemini",
                model_key=getattr(provider, "resolved_model", None) or model,
                provider_models=get_provider_models(
                    provider,
                    provider_model,
                    getattr(provider, "provider_name", None) or "gemini",
                ),
            )
        messages = [
            ChatMessage(
                role="user",
                content=f"Student's starting question: {cleaned_prompt}",
            )
        ]

        full_text = ""
        provider_call_started = True
        async for chunk in provider.stream(
            messages,
            model=provider_model,
            system_prompt=_TITLE_SYSTEM_PROMPT,
            temperature=0.2,
        ):
            if chunk.text:
                full_text += chunk.text
            if chunk.is_final:
                provider_usage = dict(chunk.usage)
                provider_total_tokens = chunk.total_tokens

        await persist_usage("completed")
        if credit_reservation is not None and db is not None and user_id is not None:
            from api.services.ai_credit_billing_service import AICreditBillingService

            await AICreditBillingService(db).settle_from_usage(
                user_id=user_id,
                operation_id=operation_id,
            )
        cleaned = clean_generated_title(full_text)
        if len(cleaned) >= 2:
            return cleaned

    except Exception as exc:
        logger.warning("[title_generator] AI title generation error: %s", exc)
        try:
            await persist_usage("failed", getattr(exc, "code", "AI_GENERATION_FAILED"))
            if credit_reservation is not None and db is not None and user_id is not None:
                from api.services.ai_credit_billing_service import AICreditBillingService

                billing = AICreditBillingService(db)
                if provider_total_tokens == 0 and not provider_usage:
                    await billing.release(user_id=user_id, operation_id=operation_id)
                else:
                    await billing.settle_from_usage(
                        user_id=user_id,
                        operation_id=operation_id,
                    )
        except Exception:
            logger.exception("[title_generator] Could not persist provider usage")

    return extract_fallback_title(cleaned_prompt)
