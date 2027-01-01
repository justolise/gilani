from collections.abc import AsyncGenerator
from uuid import UUID

from sqlalchemy import event, text
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session

from api.core.config import settings

# Connection arguments passed down to asyncpg for bounded timeouts
connect_args: dict[str, object] = {
    "timeout": settings.db_connect_timeout_seconds,
    "command_timeout": settings.db_statement_timeout_seconds,
    "server_settings": {
        "statement_timeout": str(int(settings.db_statement_timeout_seconds * 1000)),
    },
}

# Supavisor / PgBouncer transaction poolers do not support asyncpg prepared
# statements when using the transaction-pooling mode.
if ":6543" in settings.database_url or "pgbouncer=true" in settings.database_url.lower():
    connect_args["statement_cache_size"] = 0
    connect_args["prepared_statement_cache_size"] = 0

engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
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


@event.listens_for(Session, "after_begin")
def _apply_rls_user_context(
    session: Session,
    _transaction: object,
    connection: Connection,
) -> None:
    """Reapply the principal to every transaction after commit or rollback."""
    user_id = session.info.get("rls_user_id")
    if user_id:
        connection.execute(
            text("SELECT set_config('app.user_id', :user_id, true)"),
            {"user_id": user_id},
        )


async def set_rls_user_context(session: AsyncSession, user_id: UUID | str) -> None:
    """Set transaction-local app.user_id and retain it for later transactions."""
    session.info["rls_user_id"] = str(user_id)
    await session.execute(
        text("SELECT set_config('app.user_id', :user_id, true)"),
        {"user_id": str(user_id)},
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session


def create_outbox_worker_session_factory() -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an isolated pool authenticated as the dedicated worker login.

    The API runtime DATABASE_URL is deliberately never used as a fallback.
    The returned engine must be disposed by the caller.
    """
    worker_url = settings.outbox_worker_database_url.strip()
    worker_role = settings.outbox_worker_login_role.strip()
    if not worker_url or not worker_role:
        raise RuntimeError(
            "Outbox processing requires OUTBOX_WORKER_DATABASE_URL and "
            "OUTBOX_WORKER_LOGIN_ROLE; the API runtime database login cannot process jobs."
        )

    parsed_url = make_url(worker_url)
    worker_username = parsed_url.username or ""
    worker_username_matches = worker_username == worker_role or (
        "." not in worker_role and worker_username.startswith(f"{worker_role}.")
    )
    if not worker_username_matches:
        raise RuntimeError(
            "OUTBOX_WORKER_DATABASE_URL username must match OUTBOX_WORKER_LOGIN_ROLE."
        )
    runtime_url = make_url(settings.database_url)
    runtime_role = runtime_url.username
    runtime_role_base = (runtime_role or "").split(".", 1)[0]
    if parsed_url.database != runtime_url.database:
        raise RuntimeError("The outbox worker URL must target the same database as DATABASE_URL.")
    if worker_role in {
        "gilani_runtime",
        runtime_role,
        runtime_role_base,
        settings.database_migration_role.strip(),
    }:
        raise RuntimeError(
            "The outbox worker must use a dedicated login, separate from API and migration logins."
        )

    worker_connect_args = dict(connect_args)
    if ":6543" in worker_url or "pgbouncer=true" in worker_url.lower():
        worker_connect_args["statement_cache_size"] = 0
        worker_connect_args["prepared_statement_cache_size"] = 0

    worker_engine = create_async_engine(
        worker_url,
        pool_pre_ping=True,
        pool_recycle=300,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        connect_args=worker_connect_args,
    )
    worker_factory = async_sessionmaker(
        bind=worker_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    return worker_engine, worker_factory


_ALLOWED_RLS_SERVICE_CONTEXTS = frozenset(
    {
        "payments_callback",
        "weekly_digest",
        "revision_reminders",
        "curriculum_ingestion",
        "billing_reconciliation",
        "contact_form",
        "chat_completion",
        "account_deletion",
        "account_deletion_status",
        "account_deletion_admin",
        "outbox_worker",
    }
)


async def set_rls_service_context(session: AsyncSession, service_context: str) -> None:
    """Set an allow-listed, transaction-local context for authenticated workers."""
    if service_context not in _ALLOWED_RLS_SERVICE_CONTEXTS:
        raise ValueError("Unsupported RLS service context.")
    await session.execute(
        text("SELECT set_config('app.service_context', :service_context, true)"),
        {"service_context": service_context},
    )
