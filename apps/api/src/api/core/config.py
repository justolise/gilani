from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as pkg_version

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_app_version() -> str:
    try:
        return pkg_version("api")
    except PackageNotFoundError:
        return "4.0.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str
    app_version: str = Field(default_factory=_default_app_version)
    environment: str
    debug: bool = False

    # Database & Cache (loaded from .env / environment)
    database_url: str
    database_migration_url: str
    database_migration_role: str = ""
    redis_url: str
    # Dedicated background-worker connection. Never reuse the API runtime login.
    outbox_worker_database_url: str = ""
    outbox_worker_login_role: str = ""

    # CORS (loaded from .env / environment)
    allowed_origins: list[str] = Field(default_factory=list)

    # Provider-neutral OIDC / JWT verification (loaded from .env / environment)
    auth_issuer: str = ""
    auth_audience: str = ""
    auth_jwks_url: str = ""
    auth_jwt_secret: str = ""

    # Dedicated signing secret for newsletter unsubscribe tokens
    newsletter_unsubscribe_secret: str = ""

    # Provider-neutral Object Storage (loaded from .env / environment)
    storage_provider: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    s3_bucket: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""

    # Provider-neutral LLM (loaded from .env / environment)
    llm_provider: str = "gemini"  # "gemini" | "groq" | "anthropic" | "openai" | "fallback"
    ai_model_routing_enabled: bool = False
    ai_billing_enabled: bool = False
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-sonnet-20241022"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # External tool integrations (all optional — gracefully disabled if unset)
    judge0_api_key: str = ""  # Code execution sandbox (evaluateCode tool)
    tavily_api_key: str = ""  # Web search (searchWeb tool)
    brave_search_api_key: str = ""  # Backup web search (Brave Search API)

    # Supabase (initial beta auth/storage; swappable via STORAGE_PROVIDER + AUTH_*)
    supabase_url: str = ""
    supabase_service_key: str = ""

    # Embedding (pgvector RAG pipeline — provider-neutral)
    embedding_model: str = "gemini-embedding-001"
    embedding_api_key: str = ""  # falls back to gemini_api_key if unset

    # Document ingestion
    document_chunk_size: int = 800
    document_chunk_overlap: int = 100
    note_max_upload_bytes: int = 20 * 1024 * 1024  # 20 MB
    document_max_pages: int = 30
    document_max_chars: int = 40_000
    document_max_archive_bytes: int = 50 * 1024 * 1024
    document_ocr_languages: str = "eng"
    document_ocr_timeout_seconds: float = 20.0
    document_ocr_dpi: int = 150

    # Background worker
    arq_redis_url: str = ""  # falls back to redis_url if unset

    # Transactional Email (Resend or SMTP)
    resend_api_key: str = ""
    resend_api_url: str = "https://api.resend.com/emails"
    email_from_name: str = "GilaniAI"
    email_from_address: str = "noreply@gilaniai.site"
    email_admin_address: str = "support@gilaniai.site"
    app_url: str = "https://gilaniai.site"
    site_url: str = "https://gilaniai.site"

    # M-Pesa (Safaricom Daraja API — required for payments in production)
    mpesa_env: str = "sandbox"  # "sandbox" | "production"
    mpesa_api_url: str = ""  # optional override; defaults by mpesa_env
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = "174379"  # default: Safaricom sandbox shortcode
    mpesa_passkey: str = ""
    mpesa_callback_url: str = ""  # must be HTTPS and publicly reachable
    mpesa_callback_secret: str = ""  # HMAC secret for callback signature validation
    mpesa_allowed_ips: str = ""  # Comma-separated Safaricom callback IPs/CIDRs
    mpesa_trusted_proxy_ips: str = ""  # Proxy IPs/CIDRs allowed to supply X-Forwarded-For

    # Rate limiting (EAT-aligned daily quotas)
    rate_limit_free_messages: int = 10
    rate_limit_free_quizzes: int = 2
    rate_limit_free_planners: int = 2
    rate_limit_free_notes: int = 2
    rate_limit_pro_messages: int = 50
    rate_limit_pro_quizzes: int = 10
    rate_limit_pro_planners: int = 10
    rate_limit_pro_notes: int = 5

    # Cron authentication secret (for scheduled tasks / periodic jobs)
    cron_secret: str = ""

    # Zapier webhook integration (optional)
    zapier_webhook_url: str = ""
    zapier_webhook_secret: str = ""

    # SMS / Africa's Talking integration (optional)
    at_username: str = "sandbox"
    at_api_key: str = ""

    # Web Push / VAPID (optional)
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_subject: str = "mailto:noreply@gilaniai.site"

    # Sandboxed Code Execution (optional E2B; Piston free fallback needs no key)
    e2b_api_key: str = ""

    # Resilience & Timeouts (all configurable via env — sensible defaults)
    db_connect_timeout_seconds: float = 5.0
    db_statement_timeout_seconds: float = 15.0
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_timeout_seconds: float = 10.0

    redis_timeout_seconds: float = 5.0
    ai_request_timeout_seconds: float = 30.0
    ai_circuit_breaker_failures: int = 5
    ai_circuit_breaker_recovery_seconds: float = 30.0
    ai_max_concurrent_chats: int = 100

    storage_timeout_seconds: float = 15.0
    storage_circuit_breaker_failures: int = 3
    storage_circuit_breaker_recovery_seconds: float = 20.0


# Pydantic loads required settings fields from the environment at runtime.
settings = Settings()  # pyright: ignore[reportCallIssue]
