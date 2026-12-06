from collections.abc import AsyncGenerator
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from api.core.config import settings

# Connection arguments passed down to asyncpg for bounded timeouts
connect_args: dict[str, object] = {
    "timeout": settings.db_connect_timeout_seconds,
    "command_timeout": settings.db_statement_timeout_seconds,
    "server_settings": {
        "statement_timeout": str(int(settings.db_statement_timeout_seconds * 1000)),
    },
}

# Supavisor transaction pooler (port 6543) does not support asyncpg prepared statements
if ":6543" in settings.database_url:
    connect_args["statement_cache_size"] = 0
    connect_args["prepared_statement_cache_size"] = 0

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=False,
    pool_recycle=300,
    pool_size=settings.db_pool_size,
    max_overflow=settings.db_max_overflow,
    pool_timeout=settings.db_pool_timeout_seconds,
    connect_args=connect_args,
)

async_session_factory = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def set_rls_user_context(session: AsyncSession, user_id: UUID | str) -> None:
    """Set transaction-local app.user_id for portable PostgreSQL RLS policies."""
    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
