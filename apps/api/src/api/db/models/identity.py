import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from api.db.models.base import Base, TimestampMixin


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "identity"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True, index=True)
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    tokens_valid_after: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class UserIdentity(TimestampMixin, Base):
    __tablename__ = "user_identities"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_user_identities_issuer_subject"),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    issuer: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)


class UserProfile(TimestampMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        primary_key=True,
    )
    display_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    curriculum: Mapped[str | None] = mapped_column(String(120), nullable=True)
    grade_level: Mapped[str | None] = mapped_column(String(120), nullable=True)
    onboarding_completed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    preferences: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class GuardianConsent(TimestampMixin, Base):
    """Auditable, single-use guardian consent request for a minor learner."""

    __tablename__ = "guardian_consents"
    __table_args__ = {"schema": "identity"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    child_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    guardian_email: Mapped[str] = mapped_column(String(320), nullable=False)
    guardian_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    relationship: Mapped[str | None] = mapped_column(String(40), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    policy_version: Mapped[str] = mapped_column(String(32), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = {"schema": "identity"}

    key: Mapped[str] = mapped_column(String(32), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class UserRole(TimestampMixin, Base):
    __tablename__ = "user_roles"
    __table_args__ = (
        UniqueConstraint("user_id", "role_key", name="uq_user_roles_user_role"),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role_key: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("identity.roles.key", ondelete="RESTRICT"),
        nullable=False,
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Permission(Base):
    __tablename__ = "permissions"
    __table_args__ = {"schema": "identity"}

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = {"schema": "identity"}

    role_key: Mapped[str] = mapped_column(
        String(32),
        ForeignKey("identity.roles.key", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_key: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("identity.permissions.key", ondelete="CASCADE"),
        primary_key=True,
    )


class UserRoleHistory(Base):
    __tablename__ = "user_role_history"
    __table_args__ = {"schema": "identity"}

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    previous_role: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_role: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class UserSettings(TimestampMixin, Base):
    """
    Dedicated permanent storage for all user-configurable settings.

    Replaces the loose JSONB preferences blob in UserProfile.
    One row per user; created on first access, CASCADE deleted with user.
    """

    __tablename__ = "user_settings"
    __table_args__ = {"schema": "identity"}

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    # ── Locale ────────────────────────────────────────────────────────────
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="en")
    date_format: Mapped[str] = mapped_column(String(20), nullable=False, default="YYYY-MM-DD")
    time_zone: Mapped[str] = mapped_column(String(64), nullable=False, default="Africa/Nairobi")

    # ── Pedagogical ───────────────────────────────────────────────────────
    tutor_tone: Mapped[str] = mapped_column(String(50), nullable=False, default="encouraging")
    tutor_style: Mapped[str] = mapped_column(String(50), nullable=False, default="socratic")
    tutor_depth: Mapped[str] = mapped_column(String(50), nullable=False, default="standard")
    latex_auto_render: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    code_execution_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )

    # ── Consent & cookies ─────────────────────────────────────────────────
    disclaimer_accepted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    cookie_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    cookie_categories: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default='["necessary"]'
    )
    analytics_consent: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )

    # ── Profile extras ────────────────────────────────────────────────────
    avatar_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # ── Role-specific blobs (JSONB for forward-compatibility) ─────────────
    teacher_settings: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    admin_settings: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )

    # ── Catch-all for future custom prefs ────────────────────────────────
    custom_preferences: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )


class School(TimestampMixin, Base):
    """A school or educational organisation that must be verified by an admin."""

    __tablename__ = "schools"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_schools_slug"),
        CheckConstraint(
            "status IN ('pending', 'verified', 'rejected', 'suspended')",
            name="valid_school_status",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), nullable=False)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    website: Mapped[str | None] = mapped_column(String(512), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    country: Mapped[str] = mapped_column(
        String(2), nullable=False, default="KE", server_default="KE"
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class TeacherApplication(TimestampMixin, Base):
    """A teacher's request to be approved as an independent or school-affiliated teacher."""

    __tablename__ = "teacher_applications"
    __table_args__ = (
        CheckConstraint(
            "application_type IN ('independent', 'school')",
            name="valid_teacher_application_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'needs_information', 'approved', 'rejected', 'withdrawn')",
            name="valid_teacher_application_status",
        ),
        CheckConstraint(
            "(application_type = 'independent' AND school_id IS NULL) OR "
            "(application_type = 'school')",
            name="valid_teacher_application_school",
        ),
        Index(
            "uq_teacher_applications_open_user",
            "user_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'needs_information')"),
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    application_type: Mapped[str] = mapped_column(String(24), nullable=False)
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.schools.id", ondelete="RESTRICT"), nullable=True
    )
    school_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    school_contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    school_website: Mapped[str | None] = mapped_column(String(512), nullable=True)
    subjects: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    qualifications: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    years_experience: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    professional_bio: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class TeacherProfile(TimestampMixin, Base):
    """Approved teacher credentials and teaching specialisations."""

    __tablename__ = "teacher_profiles"
    __table_args__ = (
        CheckConstraint(
            "application_type IN ('independent', 'school')",
            name="valid_teacher_profile_type",
        ),
        CheckConstraint(
            "verification_status IN ('pending', 'verified', 'suspended')",
            name="valid_teacher_profile_status",
        ),
        {"schema": "identity"},
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.users.id", ondelete="CASCADE"), primary_key=True
    )
    application_type: Mapped[str] = mapped_column(String(24), nullable=False)
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.schools.id", ondelete="RESTRICT"), nullable=True
    )
    subjects: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default="[]")
    qualifications: Mapped[list] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    years_experience: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    professional_bio: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SchoolMembership(TimestampMixin, Base):
    """A user's requested or approved membership in a school."""

    __tablename__ = "school_memberships"
    __table_args__ = (
        UniqueConstraint("school_id", "user_id", name="uq_school_memberships_school_user"),
        CheckConstraint(
            "member_role IN ('teacher', 'student', 'school_admin')",
            name="valid_school_member_role",
        ),
        CheckConstraint(
            "status IN ('pending', 'active', 'rejected', 'revoked')",
            name="valid_school_membership_status",
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    school_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.schools.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    member_role: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    invited_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class TeacherStudentAssignment(TimestampMixin, Base):
    """Explicit teacher-to-student relationship; school assignments require verified membership."""

    __tablename__ = "teacher_student_assignments"
    __table_args__ = (
        CheckConstraint("teacher_id <> student_id", name="teacher_assignment_distinct_users"),
        CheckConstraint(
            "status IN ('pending', 'active', 'declined', 'revoked')",
            name="valid_teacher_assignment_status",
        ),
        Index(
            "uq_teacher_student_assignments_open_pair",
            "teacher_id",
            "student_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'active')"),
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    teacher_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    student_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    school_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("identity.schools.id", ondelete="RESTRICT"), nullable=True
    )
    requested_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="pending", server_default="pending"
    )
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AccountDeletionRequest(TimestampMixin, Base):
    """Dedicated durable lifecycle record for account deletion requests."""

    __tablename__ = "account_deletion_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('requested', 'confirmed', 'queued', 'processing', "
            "'retry_wait', 'completed', 'failed', 'cancelled')",
            name="valid_account_deletion_request_status",
        ),
        Index(
            "uq_account_deletion_requests_active_user",
            "user_id",
            unique=True,
            postgresql_where=text(
                "status IN ('requested', 'confirmed', 'queued', 'processing', 'retry_wait')"
            ),
        ),
        {"schema": "identity"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("identity.users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    outbox_event_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("commerce.outbox_events.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="queued", server_default="queued"
    )
    processing_stage: Mapped[str | None] = mapped_column(String(48), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    status_token_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    requested_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
