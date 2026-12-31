import uuid
from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from api.db.models.base import Base, TimestampMixin


class PaymentPriceVersion(Base):
    __tablename__ = "payment_price_versions"
    __table_args__ = (
        UniqueConstraint("plan_key", "version", name="uq_payment_price_version_plan"),
        Index(
            "ix_payment_price_versions_plan_effective",
            "plan_key",
            "effective_from",
            "effective_to",
        ),
        Index(
            "uq_payment_price_versions_current",
            "plan_key",
            unique=True,
            postgresql_where=text("effective_to IS NULL"),
        ),
        CheckConstraint("version > 0", name="ck_payment_price_versions_version_positive"),
        CheckConstraint(
            "plan_key IN ('pro', 'topup')",
            name="ck_payment_price_versions_supported_plan",
        ),
        CheckConstraint(
            "currency = 'KES'",
            name="ck_payment_price_versions_currency_kes",
        ),
        CheckConstraint(
            "(plan_key = 'pro' AND amount_kes > 0 AND tokens_per_kes IS NULL "
            "AND minimum_amount_kes IS NULL) OR "
            "(plan_key = 'topup' AND amount_kes IS NULL AND tokens_per_kes > 0 "
            "AND minimum_amount_kes > 0)",
            name="ck_payment_price_versions_plan_price_shape",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_payment_price_versions_effective_range",
        ),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    plan_key: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="KES", server_default="KES"
    )
    amount_kes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_per_kes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    minimum_amount_kes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = {"schema": "commerce"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    phone_number: Mapped[str | None] = mapped_column(String(16), nullable=True)
    checkout_request_id: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    amount_kes: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payment_price_version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    topup_credits: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    provider_receipt: Mapped[str | None] = mapped_column(String(128), nullable=True)


class Subscription(TimestampMixin, Base):
    __tablename__ = "subscriptions"
    __table_args__ = {"schema": "commerce"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    plan_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source_payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.payments.id", ondelete="RESTRICT"),
        nullable=True,
    )


class WalletAccount(TimestampMixin, Base):
    __tablename__ = "wallet_accounts"
    __table_args__ = {"schema": "commerce"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    # Legacy physical column name; this balance is GilaniAI purchased credits,
    # never provider-specific model tokens.
    balance_tokens: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    included_credits_remaining: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    included_period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    included_period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    billing_hold: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class WalletLedgerEntry(Base):
    __tablename__ = "wallet_ledger_entries"
    __table_args__ = {"schema": "commerce"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    payment_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.payments.id", ondelete="RESTRICT"),
        nullable=True,
    )
    # The database foreign key is added by the later AI billing migration.
    # Keep this as a plain UUID so the baseline can precede the AI usage table.
    ai_usage_event_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    ai_credit_reservation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(160), nullable=True, unique=True)
    delta_tokens: Mapped[int] = mapped_column(BigInteger, nullable=False)
    entry_type: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PaymentFulfilment(Base):
    __tablename__ = "payment_fulfilments"
    __table_args__ = (
        UniqueConstraint("payment_id", name="uq_payment_fulfilments_payment_id"),
        {"schema": "commerce"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    payment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.payments.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fulfilled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class OutboxEvent(TimestampMixin, Base):
    __tablename__ = "outbox_events"
    __table_args__ = {"schema": "commerce"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processing_stage: Mapped[str | None] = mapped_column(String(48), nullable=True)
    last_error_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
