"""AI model catalogue, effective-dated provider prices and billing records."""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.schema import conv

from api.db.models.base import Base, TimestampMixin


class AIModelCatalog(TimestampMixin, Base):
    """Server-owned model catalogue. Client input never controls provider routing."""

    __tablename__ = "ai_model_catalog"
    __table_args__ = (
        UniqueConstraint("provider_key", "model_key", name="uq_ai_model_provider_model"),
        CheckConstraint(
            "provider_key IN ('gemini', 'openai', 'anthropic', 'groq')",
            name=conv("ck_ai_model_catalog_supported_provider"),
        ),
        CheckConstraint(
            "context_window_tokens IS NULL OR context_window_tokens > 0",
            name=conv("ck_ai_model_catalog_context_window_positive"),
        ),
        CheckConstraint(
            "max_output_tokens IS NULL OR max_output_tokens > 0",
            name=conv("ck_ai_model_catalog_max_output_positive"),
        ),
        CheckConstraint(
            "routing_priority >= 0",
            name=conv("ck_ai_model_catalog_routing_priority_nonnegative"),
        ),
        CheckConstraint(
            "jsonb_typeof(supported_tasks) = 'array'",
            name=conv("ck_ai_model_catalog_supported_tasks_array"),
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    supported_tasks: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    capabilities: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    context_window_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    routing_priority: Mapped[int] = mapped_column(
        Integer, nullable=False, default=100, server_default="100"
    )
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)


class AIModelPriceVersion(Base):
    """Immutable, effective-dated provider price schedule for one model."""

    __tablename__ = "ai_model_price_versions"
    __table_args__ = (
        UniqueConstraint("model_id", "version", name="uq_ai_model_price_version"),
        CheckConstraint("version > 0", name=conv("ck_ai_model_price_versions_version_positive")),
        CheckConstraint(
            "input_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_input_price_nonnegative"),
        ),
        CheckConstraint(
            "output_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_output_price_nonnegative"),
        ),
        CheckConstraint(
            "cached_input_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_cached_price_nonnegative"),
        ),
        CheckConstraint(
            "reasoning_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_reasoning_price_nonnegative"),
        ),
        CheckConstraint(
            "cache_write_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_cache_write_price_nonnegative"),
        ),
        CheckConstraint(
            "audio_input_usd_per_million IS NULL OR audio_input_usd_per_million >= 0",
            name=conv("ck_ai_model_price_versions_audio_input_usd_nonnegative"),
        ),
        CheckConstraint(
            "audio_input_credits_per_million IS NULL OR audio_input_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_audio_input_minute_credits_nonnegative"),
        ),
        CheckConstraint(
            "audio_usd_per_minute IS NULL OR audio_usd_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_minute_usd_nonnegative"),
        ),
        CheckConstraint(
            "audio_credits_per_minute IS NULL OR audio_credits_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_minute_credits_nonnegative"),
        ),
        CheckConstraint(
            "audio_input_usd_per_minute IS NULL OR audio_input_usd_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_input_minute_price_nonnegative"),
        ),
        CheckConstraint(
            "audio_output_usd_per_minute IS NULL OR audio_output_usd_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_output_minute_price_nonnegative"),
        ),
        CheckConstraint(
            "audio_input_credits_per_minute IS NULL OR audio_input_credits_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_input_minute_credits_nonnegative"),
        ),
        CheckConstraint(
            "audio_output_credits_per_minute IS NULL OR audio_output_credits_per_minute >= 0",
            name=conv("ck_ai_model_price_versions_audio_output_minute_credits_nonnegative"),
        ),
        CheckConstraint(
            "input_credits_per_million IS NULL OR input_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_input_credits_nonnegative"),
        ),
        CheckConstraint(
            "output_credits_per_million IS NULL OR output_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_output_credits_nonnegative"),
        ),
        CheckConstraint(
            "cached_input_credits_per_million IS NULL OR cached_input_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_cached_credits_nonnegative"),
        ),
        CheckConstraint(
            "reasoning_credits_per_million IS NULL OR reasoning_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_reasoning_credits_nonnegative"),
        ),
        CheckConstraint(
            "cache_write_credits_per_million IS NULL OR cache_write_credits_per_million >= 0",
            name=conv("ck_ai_model_price_versions_cache_write_credits_nonnegative"),
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name=conv("ck_ai_model_price_versions_valid_effective_range"),
        ),
        Index("ix_ai_model_price_effective", "model_id", "effective_from", "effective_to"),
        Index(
            "uq_ai_model_price_current",
            "model_id",
            unique=True,
            postgresql_where=text("effective_to IS NULL"),
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.ai_model_catalog.id", ondelete="RESTRICT"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="USD", server_default="USD"
    )
    input_usd_per_million: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    output_usd_per_million: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    cached_input_usd_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    reasoning_usd_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    cache_write_usd_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    audio_input_usd_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    audio_input_credits_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True, default=None
    )
    audio_usd_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    audio_credits_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True, default=None
    )
    audio_input_usd_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    audio_output_usd_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True, default=None
    )
    audio_input_credits_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True, default=None
    )
    audio_output_credits_per_minute: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True, default=None
    )
    input_credits_per_million: Mapped[Decimal | None] = mapped_column(Numeric(20, 6), nullable=True)
    output_credits_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    cached_input_credits_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    reasoning_credits_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    cache_write_credits_per_million: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 6), nullable=True
    )
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AITaskRoutingPolicy(TimestampMixin, Base):
    """Admin-controlled model and budget policy for one task and subscription plan."""

    __tablename__ = "ai_task_routing_policies"
    __table_args__ = (
        UniqueConstraint(
            "task_type",
            "plan_key",
            name="uq_ai_task_routing_policy_task_plan",
        ),
        CheckConstraint("version > 0", name=conv("ck_ai_task_routing_policies_version_positive")),
        CheckConstraint(
            "max_input_tokens IS NULL OR max_input_tokens > 0",
            name=conv("ck_ai_task_routing_policies_input_tokens_positive"),
        ),
        CheckConstraint(
            "max_output_tokens IS NULL OR max_output_tokens > 0",
            name=conv("ck_ai_task_routing_policies_output_tokens_positive"),
        ),
        CheckConstraint(
            "max_operation_cost_usd IS NULL OR max_operation_cost_usd >= 0",
            name=conv("ck_ai_task_routing_policies_cost_nonnegative"),
        ),
        CheckConstraint(
            "max_operation_credits IS NULL OR max_operation_credits >= 0",
            name=conv("ck_ai_task_routing_policies_credits_nonnegative"),
        ),
        CheckConstraint(
            "jsonb_typeof(fallback_model_ids) = 'array'",
            name=conv("ck_ai_task_routing_policies_fallbacks_array"),
        ),
        CheckConstraint(
            "task_type IN ("
            "'chat', 'quiz_generation', 'study_plan_generation', 'thread_title', "
            "'rag_query_embedding', 'quiz_rag_embedding', 'note_embedding', "
            "'global_resource_embedding', 'audio_transcription')",
            name=conv("ck_ai_task_routing_policies_supported_task"),
        ),
        Index(
            "ix_ai_task_routing_policy_task_plan_enabled",
            "task_type",
            "plan_key",
            "enabled",
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_key: Mapped[str] = mapped_column(
        String(64), nullable=False, default="*", server_default="*"
    )
    primary_model_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.ai_model_catalog.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fallback_model_ids: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )
    allow_fallback: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    max_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_operation_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(20, 10), nullable=True)
    max_operation_credits: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


class PlanEntitlement(TimestampMixin, Base):
    """Configurable monthly AI credit allowance and per-operation cap by plan."""

    __tablename__ = "plan_entitlements"
    __table_args__ = (
        CheckConstraint(
            "monthly_included_credits >= 0",
            name="ck_plan_entitlements_monthly_credits_nonnegative",
        ),
        CheckConstraint(
            "max_operation_credits >= 0",
            name="ck_plan_entitlements_operation_cap_nonnegative",
        ),
        CheckConstraint(
            "monthly_credit_spend_cap IS NULL OR monthly_credit_spend_cap >= 0",
            name=conv("ck_plan_entitlements_monthly_credit_spend_cap_nonnegative"),
        ),
        CheckConstraint(
            "monthly_credit_spend_cap IS NULL "
            "OR monthly_credit_spend_cap >= monthly_included_credits",
            name=conv("ck_plan_entitlements_monthly_cap_covers_allowance"),
        ),
        {"schema": "commerce"},
    )

    plan_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    monthly_included_credits: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    max_operation_credits: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    monthly_credit_spend_cap: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    billing_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


class AIUsageEvent(Base):
    """One provider invocation's measured usage and immutable cost attribution."""

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        UniqueConstraint("operation_id", "provider_call_index", name="uq_ai_usage_operation_call"),
        CheckConstraint(
            "provider_call_index >= 0",
            name=conv("ck_ai_usage_events_provider_call_index_nonnegative"),
        ),
        CheckConstraint(
            "billing_scope IN ('user', 'platform')",
            name=conv("ck_ai_usage_events_valid_billing_scope"),
        ),
        CheckConstraint(
            "(billing_scope = 'user' AND user_id IS NOT NULL) OR "
            "(billing_scope = 'platform' AND user_id IS NULL)",
            name=conv("ck_ai_usage_events_billing_scope_user_consistency"),
        ),
        CheckConstraint(
            "input_tokens >= 0",
            name=conv("ck_ai_usage_events_input_tokens_nonnegative"),
        ),
        CheckConstraint(
            "output_tokens >= 0",
            name=conv("ck_ai_usage_events_output_tokens_nonnegative"),
        ),
        CheckConstraint(
            "cached_input_tokens >= 0",
            name=conv("ck_ai_usage_events_cached_input_tokens_nonnegative"),
        ),
        CheckConstraint(
            "cache_write_input_tokens >= 0",
            name=conv("ck_ai_usage_events_cache_write_input_tokens_nonnegative"),
        ),
        CheckConstraint(
            "reasoning_tokens >= 0",
            name=conv("ck_ai_usage_events_reasoning_tokens_nonnegative"),
        ),
        CheckConstraint(
            "total_tokens >= 0",
            name=conv("ck_ai_usage_events_total_tokens_nonnegative"),
        ),
        CheckConstraint(
            "quoted_customer_charge_credits >= 0",
            name=conv("ck_ai_usage_events_customer_charge_nonnegative"),
        ),
        CheckConstraint(
            "quoted_customer_charge_exact IS NULL OR quoted_customer_charge_exact >= 0",
            name=conv("ck_ai_usage_events_exact_customer_charge_nonnegative"),
        ),
        CheckConstraint(
            "status IN ('completed', 'interrupted', 'failed', 'partial')",
            name=conv("ck_ai_usage_events_valid_status"),
        ),
        CheckConstraint(
            "usage_source IN ('provider', 'provider_total_only', 'estimated', 'unknown')",
            name=conv("ck_ai_usage_events_valid_usage_source"),
        ),
        Index("ix_ai_usage_user_created", "user_id", "created_at"),
        Index("ix_ai_usage_provider_model_created", "provider_key", "model_key", "created_at"),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    provider_call_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=True,
    )
    billing_scope: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    assistant_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    request_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    model_key: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    usage_source: Mapped[str] = mapped_column(String(24), nullable=False)
    input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cached_input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    cache_write_input_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    reasoning_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    modality_usage: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    provider_usage: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    provider_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(20, 10), nullable=True)
    quoted_customer_charge_credits: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    quoted_customer_charge_exact: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True
    )
    price_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.ai_model_price_versions.id", ondelete="RESTRICT"),
        nullable=True,
    )
    routing_policy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    metadata_: Mapped[dict] = mapped_column("metadata", JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AICreditReservation(Base):
    """Idempotent reservation and settlement of included and purchased credits."""

    __tablename__ = "ai_credit_reservations"
    __table_args__ = (
        UniqueConstraint("operation_id", name="uq_ai_credit_reservation_operation"),
        Index(
            "ix_ai_credit_reservations_status_expires_at",
            "status",
            "expires_at",
        ),
        Index(
            "ix_ai_credit_reservations_user_created",
            "user_id",
            "created_at",
        ),
        CheckConstraint(
            "reserved_credits >= 0",
            name=conv("ck_ai_credit_reservations_reserved_credits_nonnegative"),
        ),
        CheckConstraint(
            "settled_credits >= 0",
            name=conv("ck_ai_credit_reservations_settled_credits_nonnegative"),
        ),
        CheckConstraint(
            "included_credits >= 0",
            name=conv("ck_ai_credit_reservations_included_credits_nonnegative"),
        ),
        CheckConstraint(
            "purchased_credits >= 0",
            name=conv("ck_ai_credit_reservations_purchased_credits_nonnegative"),
        ),
        CheckConstraint(
            "unpaid_credits >= 0",
            name=conv("ck_ai_credit_reservations_unpaid_credits_nonnegative"),
        ),
        CheckConstraint(
            "max_operation_cost_usd IS NULL OR max_operation_cost_usd >= 0",
            name=conv("ck_ai_credit_reservations_max_operation_cost_nonnegative"),
        ),
        CheckConstraint(
            "max_operation_credits IS NULL OR max_operation_credits >= 0",
            name=conv("ck_ai_credit_reservations_max_operation_credits_nonnegative"),
        ),
        CheckConstraint(
            "monthly_credit_spend_cap IS NULL OR monthly_credit_spend_cap >= 0",
            name=conv("ck_ai_credit_reservations_monthly_credit_spend_cap_nonnegative"),
        ),
        CheckConstraint(
            "max_input_tokens IS NULL OR max_input_tokens > 0",
            name=conv("ck_ai_credit_reservations_max_input_tokens_positive"),
        ),
        CheckConstraint(
            "max_output_tokens IS NULL OR max_output_tokens > 0",
            name=conv("ck_ai_credit_reservations_max_output_tokens_positive"),
        ),
        CheckConstraint(
            "status IN ('reserved', 'settled', 'released', 'expired', 'needs_review')",
            name=conv("ck_ai_credit_reservations_valid_status"),
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    operation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    plan_key: Mapped[str] = mapped_column(String(64), nullable=False, default="free")
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    reserved_credits: Mapped[int] = mapped_column(BigInteger, nullable=False)
    settled_credits: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    unpaid_credits: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    included_credits: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    purchased_credits: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    included_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    included_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    task_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    routing_policy_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    max_operation_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(20, 10), nullable=True)
    max_operation_credits: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    monthly_credit_spend_cap: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    provider_cost_reserved_usd: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 10), nullable=True
    )
    provider_cost_provider_keys: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    max_input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="reserved")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AIProviderSpendLimit(TimestampMixin, Base):
    """Admin-managed monthly USD ceiling for all providers or one provider."""

    __tablename__ = "ai_provider_spend_limits"
    __table_args__ = (
        CheckConstraint(
            "provider_key IN ('*', 'gemini', 'openai', 'anthropic', 'groq')",
            name=conv("ck_ai_provider_spend_limits_provider_key"),
        ),
        CheckConstraint(
            "monthly_limit_usd >= 0",
            name=conv("ck_ai_provider_spend_limits_monthly_limit_nonnegative"),
        ),
        {"schema": "commerce"},
    )

    provider_key: Mapped[str] = mapped_column(String(40), primary_key=True)
    monthly_limit_usd: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)


class AIProviderInvoice(Base):
    """Immutable provider invoice header imported for aggregate cost reconciliation."""

    __tablename__ = "ai_provider_invoices"
    __table_args__ = (
        UniqueConstraint(
            "provider_key",
            "invoice_reference",
            name="uq_ai_provider_invoice_reference",
        ),
        Index(
            "ix_ai_provider_invoices_provider_period",
            "provider_key",
            "period_start",
            "period_end",
        ),
        CheckConstraint(
            "period_end >= period_start",
            name=conv("ck_ai_provider_invoices_valid_period"),
        ),
        CheckConstraint(
            "total_reported_cost_usd >= 0",
            name=conv("ck_ai_provider_invoices_cost_nonnegative"),
        ),
        CheckConstraint(
            "line_count > 0",
            name=conv("ck_ai_provider_invoices_line_count_positive"),
        ),
        CheckConstraint(
            "currency = 'USD'",
            name=conv("ck_ai_provider_invoices_currency_usd"),
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider_key: Mapped[str] = mapped_column(String(40), nullable=False)
    invoice_reference: Mapped[str] = mapped_column(String(160), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="USD")
    total_reported_cost_usd: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, nullable=False)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    imported_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )


class AIProviderInvoiceLine(Base):
    """Provider/model cost total for one invoice period."""

    __tablename__ = "ai_provider_invoice_lines"
    __table_args__ = (
        UniqueConstraint(
            "invoice_id",
            "model_key",
            name="uq_ai_provider_invoice_line_model",
        ),
        CheckConstraint(
            "reported_cost_usd >= 0",
            name=conv("ck_ai_provider_invoice_lines_cost_nonnegative"),
        ),
        Index("ix_ai_provider_invoice_lines_invoice", "invoice_id"),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    invoice_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.ai_provider_invoices.id", ondelete="RESTRICT"),
        nullable=False,
    )
    model_key: Mapped[str] = mapped_column(String(160), nullable=False)
    line_reference: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reported_cost_usd: Mapped[Decimal] = mapped_column(Numeric(20, 10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=text("now()")
    )
