"""Durable background generation of conversation titles."""

from __future__ import annotations

import logging
import uuid

from api.db.repositories.learning_repository import LearningRepository
from api.db.session import async_session_factory, set_rls_user_context

logger = logging.getLogger(__name__)

_GENERIC_TITLES = {
    "",
    "new chat",
    "untitled",
    "study session",
    "new study session",
}


async def generate_thread_title_task(
    ctx: dict[str, object],
    thread_id: str,
    user_id: str,
    prompt: str,
    model: str,
) -> None:
    """Generate a title outside the request stream, then persist it if still generic."""
    from api.ai.title_generator import generate_thread_title

    try:
        async with async_session_factory() as session:
            resolved_user_id = uuid.UUID(user_id)
            await set_rls_user_context(session, resolved_user_id)
            # Do not hold a database transaction or connection during model generation.
            await session.commit()
            title = await generate_thread_title(
                prompt,
                model=model,
                db=session,
                user_id=resolved_user_id,
            )
            title = title.strip()[:80]
            if not title:
                return

            await set_rls_user_context(session, resolved_user_id)
            repo = LearningRepository(session)
            thread = await repo.get_thread(uuid.UUID(thread_id), resolved_user_id)
            if thread is None or (thread.title or "").strip().lower() not in _GENERIC_TITLES:
                return
            await repo.update_thread_title(uuid.UUID(thread_id), resolved_user_id, title)
            await session.commit()
    except Exception:
        logger.exception("Background thread-title generation failed thread_id=%s", thread_id)
        raise
