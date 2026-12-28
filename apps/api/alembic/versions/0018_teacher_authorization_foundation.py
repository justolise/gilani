"""Add teacher applications, school affiliations and explicit learner assignments.

Revision ID: 0018_teacher_scope
Revises: 0017_guardian_consent
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_teacher_scope"
down_revision: str | Sequence[str] | None = "0017_guardian_consent"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "schools",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(180), nullable=False),
        sa.Column("slug", sa.String(180), nullable=False),
        sa.Column("contact_email", sa.String(320), nullable=True),
        sa.Column("website", sa.String(512), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("country", sa.String(2), server_default="KE", nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'verified', 'rejected', 'suspended')",
            name="valid_school_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["identity.users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("slug", name="uq_schools_slug"),
        schema="identity",
    )
    op.create_table(
        "teacher_applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_type", sa.String(24), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("school_name", sa.String(180), nullable=True),
        sa.Column("school_contact_email", sa.String(320), nullable=True),
        sa.Column("school_website", sa.String(512), nullable=True),
        sa.Column(
            "subjects",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "qualifications",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("years_experience", sa.Integer(), server_default="0", nullable=False),
        sa.Column("professional_bio", sa.Text(), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "application_type IN ('independent', 'school')",
            name="valid_teacher_application_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'needs_information', 'approved', 'rejected', 'withdrawn')",
            name="valid_teacher_application_status",
        ),
        sa.CheckConstraint(
            "(application_type = 'independent' AND school_id IS NULL) "
            "OR application_type = 'school'",
            name="valid_teacher_application_school",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id"], ["identity.schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        schema="identity",
    )
    op.create_index(
        "ix_identity_teacher_applications_user_id",
        "teacher_applications",
        ["user_id"],
        schema="identity",
    )
    op.create_index(
        "uq_teacher_applications_open_user",
        "teacher_applications",
        ["user_id"],
        unique=True,
        schema="identity",
        postgresql_where=sa.text("status IN ('pending', 'needs_information')"),
    )
    op.create_table(
        "teacher_profiles",
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("application_type", sa.String(24), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "subjects",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "qualifications",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("years_experience", sa.Integer(), server_default="0", nullable=False),
        sa.Column("professional_bio", sa.Text(), nullable=False),
        sa.Column("verification_status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "application_type IN ('independent', 'school')",
            name="valid_teacher_profile_type",
        ),
        sa.CheckConstraint(
            "verification_status IN ('pending', 'verified', 'suspended')",
            name="valid_teacher_profile_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id"], ["identity.schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id"),
        schema="identity",
    )
    # Existing teachers were explicitly granted the teacher role by an admin.
    # Preserve their access as independent teachers while they complete the new
    # professional profile workflow.
    op.execute("""
        INSERT INTO identity.teacher_profiles (
            user_id,
            application_type,
            school_id,
            subjects,
            qualifications,
            years_experience,
            professional_bio,
            verification_status,
            approved_at,
            created_at,
            updated_at
        )
        SELECT
            user_role.user_id,
            'independent',
            NULL,
            '[]'::jsonb,
            '[]'::jsonb,
            0,
            'Existing teacher account. Update professional details in your profile.',
            'verified',
            now(),
            now(),
            now()
        FROM identity.user_roles AS user_role
        WHERE user_role.role_key = 'teacher'
          AND user_role.revoked_at IS NULL
        ON CONFLICT (user_id) DO NOTHING
    """)

    op.create_table(
        "school_memberships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("member_role", sa.String(24), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("invited_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "member_role IN ('teacher', 'student', 'school_admin')",
            name="valid_school_member_role",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'rejected', 'revoked')",
            name="valid_school_membership_status",
        ),
        sa.ForeignKeyConstraint(["school_id"], ["identity.schools.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("school_id", "user_id", name="uq_school_memberships_school_user"),
        schema="identity",
    )
    op.create_index(
        "ix_identity_school_memberships_school_id",
        "school_memberships",
        ["school_id"],
        schema="identity",
    )
    op.create_index(
        "ix_identity_school_memberships_user_id",
        "school_memberships",
        ["user_id"],
        schema="identity",
    )
    op.create_table(
        "teacher_student_assignments",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("teacher_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("school_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("requested_by", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(24), server_default="pending", nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("teacher_id <> student_id", name="teacher_assignment_distinct_users"),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'declined', 'revoked')",
            name="valid_teacher_assignment_status",
        ),
        sa.ForeignKeyConstraint(["teacher_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["identity.users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["school_id"], ["identity.schools.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        schema="identity",
    )
    op.create_index(
        "ix_identity_teacher_student_assignments_teacher_id",
        "teacher_student_assignments",
        ["teacher_id"],
        schema="identity",
    )
    op.create_index(
        "ix_identity_teacher_student_assignments_student_id",
        "teacher_student_assignments",
        ["student_id"],
        schema="identity",
    )
    op.create_index(
        "uq_teacher_student_assignments_open_pair",
        "teacher_student_assignments",
        ["teacher_id", "student_id"],
        unique=True,
        schema="identity",
        postgresql_where=sa.text("status IN ('pending', 'active')"),
    )

    # All new identity tables are protected by RLS. Admin access is always
    # derived from identity.user_roles, never client-supplied role metadata.
    for table in (
        "schools",
        "teacher_applications",
        "teacher_profiles",
        "school_memberships",
        "teacher_student_assignments",
    ):
        op.execute(f"ALTER TABLE identity.{table} ENABLE ROW LEVEL SECURITY")

    op.execute("""
        CREATE OR REPLACE FUNCTION identity.has_active_school_membership(
            p_school_id uuid,
            p_user_id uuid,
            p_member_role text
        )
        RETURNS boolean
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, identity
        AS $function$
            SELECT EXISTS (
                SELECT 1
                FROM identity.school_memberships membership
                WHERE membership.school_id = p_school_id
                  AND membership.user_id = p_user_id
                  AND membership.member_role = p_member_role
                  AND membership.status = 'active'
            )
        $function$;
        REVOKE ALL ON FUNCTION identity.has_active_school_membership(uuid, uuid, text)
            FROM PUBLIC;
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT EXECUTE ON FUNCTION
                    identity.has_active_school_membership(uuid, uuid, text)
                    TO gilani_runtime;
            END IF;
        END;
        $$;
    """)

    op.execute("""
        CREATE OR REPLACE FUNCTION identity.prevent_teacher_assignment_identity_change()
        RETURNS trigger
        LANGUAGE plpgsql
        SET search_path = pg_catalog, identity
        AS $function$
        BEGIN
            IF NEW.teacher_id IS DISTINCT FROM OLD.teacher_id
                OR NEW.student_id IS DISTINCT FROM OLD.student_id
                OR NEW.school_id IS DISTINCT FROM OLD.school_id
                OR NEW.requested_by IS DISTINCT FROM OLD.requested_by
            THEN
                RAISE EXCEPTION 'Teacher-student assignment participants are immutable'
                    USING ERRCODE = '42501';
            END IF;
            RETURN NEW;
        END;
        $function$;
        REVOKE ALL ON FUNCTION
            identity.prevent_teacher_assignment_identity_change() FROM PUBLIC;
        CREATE TRIGGER trg_teacher_assignment_identity_immutable
        BEFORE UPDATE ON identity.teacher_student_assignments
        FOR EACH ROW
        EXECUTE FUNCTION identity.prevent_teacher_assignment_identity_change();
    """)

    admin_check = """
        EXISTS (
            SELECT 1 FROM identity.user_roles ur
            WHERE ur.user_id = app.current_user_id()
              AND ur.role_key = 'admin'
              AND ur.revoked_at IS NULL
        )
    """
    op.execute(f"""
        CREATE POLICY schools_read_scope ON identity.schools
        FOR SELECT USING (
            status = 'verified' OR created_by = app.current_user_id() OR ({admin_check})
        )
    """)
    op.execute("""
        CREATE POLICY schools_create_pending ON identity.schools
        FOR INSERT WITH CHECK (created_by = app.current_user_id() AND status = 'pending')
    """)
    op.execute(f"""
        CREATE POLICY schools_admin_manage ON identity.schools
        FOR ALL USING ({admin_check}) WITH CHECK ({admin_check})
    """)

    op.execute(f"""
        CREATE POLICY teacher_applications_read_scope ON identity.teacher_applications
        FOR SELECT USING (user_id = app.current_user_id() OR ({admin_check}))
    """)
    op.execute("""
        CREATE POLICY teacher_applications_create_own ON identity.teacher_applications
        FOR INSERT WITH CHECK (
            user_id = app.current_user_id()
            AND status = 'pending'
            AND NOT EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.role_key = 'admin'
                  AND ur.revoked_at IS NULL
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_applications_edit_pending_own ON identity.teacher_applications
        FOR UPDATE
        USING (user_id = app.current_user_id() AND status IN ('pending', 'needs_information'))
        WITH CHECK (user_id = app.current_user_id() AND status IN ('pending', 'needs_information'))
    """)
    op.execute(f"""
        CREATE POLICY teacher_applications_admin_manage ON identity.teacher_applications
        FOR ALL USING ({admin_check}) WITH CHECK ({admin_check})
    """)

    op.execute(f"""
        CREATE POLICY teacher_profiles_read_scope ON identity.teacher_profiles
        FOR SELECT USING (user_id = app.current_user_id() OR ({admin_check}))
    """)
    op.execute(f"""
        CREATE POLICY teacher_profiles_admin_manage ON identity.teacher_profiles
        FOR ALL USING ({admin_check}) WITH CHECK ({admin_check})
    """)

    op.execute(f"""
        CREATE POLICY school_memberships_read_scope ON identity.school_memberships
        FOR SELECT USING (user_id = app.current_user_id() OR ({admin_check}))
    """)
    op.execute("""
        CREATE POLICY school_memberships_request_own ON identity.school_memberships
        FOR INSERT WITH CHECK (
            user_id = app.current_user_id()
            AND status = 'pending'
            AND member_role IN ('teacher', 'student')
        )
    """)
    op.execute(f"""
        CREATE POLICY school_memberships_admin_manage ON identity.school_memberships
        FOR ALL USING ({admin_check}) WITH CHECK ({admin_check})
    """)

    op.execute("""
        CREATE POLICY teacher_assignments_read_participant ON identity.teacher_student_assignments
        FOR SELECT USING (
            (
                teacher_id = app.current_user_id()
                AND EXISTS (
                    SELECT 1 FROM identity.user_roles ur
                    WHERE ur.user_id = app.current_user_id()
                      AND ur.role_key = 'teacher'
                      AND ur.revoked_at IS NULL
                )
                AND EXISTS (
                    SELECT 1 FROM identity.teacher_profiles tp
                    WHERE tp.user_id = app.current_user_id()
                      AND tp.verification_status = 'verified'
                )
            )
            OR student_id = app.current_user_id()
            OR EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.role_key = 'admin'
                  AND ur.revoked_at IS NULL
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_assignments_request_verified_teacher
        ON identity.teacher_student_assignments
        FOR INSERT WITH CHECK (
            teacher_id = app.current_user_id()
            AND requested_by = app.current_user_id()
            AND status = 'pending'
            AND EXISTS (
                SELECT 1 FROM identity.user_roles student_role
                WHERE student_role.user_id = teacher_student_assignments.student_id
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.role_key = 'teacher'
                  AND ur.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1 FROM identity.teacher_profiles tp
                WHERE tp.user_id = app.current_user_id()
                  AND tp.verification_status = 'verified'
                  AND (
                      (
                          tp.application_type = 'independent'
                          AND teacher_student_assignments.school_id IS NULL
                      )
                      OR (
                          tp.application_type = 'school'
                          AND tp.school_id = teacher_student_assignments.school_id
                          AND teacher_student_assignments.school_id IS NOT NULL
                          AND EXISTS (
                              SELECT 1 FROM identity.schools school
                              WHERE school.id = teacher_student_assignments.school_id
                                AND school.status = 'verified'
                          )
                          AND identity.has_active_school_membership(
                              teacher_student_assignments.school_id,
                               teacher_student_assignments.teacher_id,
                                'teacher'
                          )
                          AND identity.has_active_school_membership(
                              teacher_student_assignments.school_id,
                               teacher_student_assignments.student_id,
                                'student'
                          )
                      )
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_assignments_student_response
        ON identity.teacher_student_assignments
        FOR UPDATE
        USING (student_id = app.current_user_id() AND status = 'pending')
        WITH CHECK (
            student_id = app.current_user_id()
            AND status IN ('active', 'declined')
            AND EXISTS (
                SELECT 1 FROM identity.user_roles student_role
                WHERE student_role.user_id = app.current_user_id()
                  AND student_role.role_key = 'student'
                  AND student_role.revoked_at IS NULL
            )
            AND (
                school_id IS NULL
                OR identity.has_active_school_membership(
                    teacher_student_assignments.school_id,
                               teacher_student_assignments.student_id,
                                'student'
                )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_assignments_teacher_revoke
        ON identity.teacher_student_assignments
        FOR UPDATE
        USING (
            teacher_id = app.current_user_id()
            AND status IN ('pending', 'active')
            AND EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.role_key = 'teacher'
                  AND ur.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1 FROM identity.teacher_profiles tp
                WHERE tp.user_id = app.current_user_id()
                  AND tp.verification_status = 'verified'
            )
        )
        WITH CHECK (teacher_id = app.current_user_id() AND status = 'revoked')
    """)
    op.execute(f"""
        CREATE POLICY teacher_assignments_admin_manage
        ON identity.teacher_student_assignments
        FOR ALL USING ({admin_check}) WITH CHECK ({admin_check})
    """)

    op.execute("""
        DO $
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE
                ON identity.schools, identity.teacher_applications, identity.teacher_profiles,
                   identity.school_memberships, identity.teacher_student_assignments
                TO gilani_runtime;
            END IF;
        END;
        $$
    """)

    # Teachers can read only the profiles of learners with an active explicit
    # teacher-student assignment. Existing escalation access is narrowed below.
    op.execute("DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles")
    op.execute("""
        CREATE POLICY teacher_assigned_profile_read ON identity.user_profiles
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.role_key = 'teacher'
                  AND ur.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1 FROM identity.teacher_profiles tp
                WHERE tp.user_id = app.current_user_id()
                  AND tp.verification_status = 'verified'
            )
            AND (
                EXISTS (
                    SELECT 1 FROM identity.teacher_student_assignments assignment
                    WHERE assignment.teacher_id = app.current_user_id()
                      AND assignment.student_id = user_profiles.user_id
                      AND assignment.status = 'active'
                )
                OR EXISTS (
                    SELECT 1 FROM learning.escalations escalation
                    WHERE escalation.user_id = user_profiles.user_id
                      AND escalation.reviewer_id = app.current_user_id()
                      AND escalation.status IN ('open', 'in_review', 'resolved', 'closed')
                )
            )
        )
    """)

    # Close the historic global unassigned-escalation queue. A teacher can
    # access only escalations explicitly routed to them; admins retain oversight.
    teacher_role_check = """
        EXISTS (
            SELECT 1 FROM identity.user_roles ur
            WHERE ur.user_id = app.current_user_id()
              AND ur.role_key = 'teacher'
              AND ur.revoked_at IS NULL
        )
        AND EXISTS (
            SELECT 1 FROM identity.teacher_profiles tp
            WHERE tp.user_id = app.current_user_id()
              AND tp.verification_status = 'verified'
        )
    """
    op.execute("DROP POLICY IF EXISTS teacher_escalation_select ON learning.escalations")
    op.execute(f"""
        CREATE POLICY teacher_escalation_select ON learning.escalations
        FOR SELECT USING (
            (reviewer_id = app.current_user_id() AND ({teacher_role_check}))
            OR ({admin_check})
        )
    """)
    op.execute("DROP POLICY IF EXISTS teacher_escalation_update ON learning.escalations")
    op.execute(f"""
        CREATE POLICY teacher_escalation_update ON learning.escalations
        FOR UPDATE
        USING (
            (reviewer_id = app.current_user_id() AND ({teacher_role_check}))
            OR ({admin_check})
        )
        WITH CHECK (
            (reviewer_id = app.current_user_id() AND ({teacher_role_check}))
            OR ({admin_check})
        )
    """)
    op.execute(
        "DROP POLICY IF EXISTS teacher_escalation_conversation_read ON learning.conversations"
    )
    op.execute(f"""
        CREATE POLICY teacher_escalation_conversation_read ON learning.conversations
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM learning.escalations e
                WHERE e.conversation_id = conversations.id
                  AND e.reviewer_id = app.current_user_id()
                  AND ({teacher_role_check})
            )
            OR ({admin_check})
        )
    """)
    op.execute("DROP POLICY IF EXISTS teacher_escalation_message_read ON learning.messages")
    op.execute(f"""
        CREATE POLICY teacher_escalation_message_read ON learning.messages
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM learning.escalations e
                WHERE e.conversation_id = messages.conversation_id
                  AND e.user_id = messages.user_id
                  AND e.reviewer_id = app.current_user_id()
                  AND ({teacher_role_check})
            )
            OR ({admin_check})
        )
    """)
    op.execute("DROP POLICY IF EXISTS teacher_escalation_message_insert ON learning.messages")
    op.execute(f"""
        CREATE POLICY teacher_escalation_message_insert ON learning.messages
        FOR INSERT WITH CHECK (
            role = 'assistant'
            AND (
                EXISTS (
                    SELECT 1 FROM learning.escalations e
                    WHERE e.conversation_id = messages.conversation_id
                      AND e.user_id = messages.user_id
                      AND e.reviewer_id = app.current_user_id()
                      AND ({teacher_role_check})
                      AND e.status = 'resolved'
                )
                OR ({admin_check})
            )
        )
    """)
    op.execute(
        "DROP POLICY IF EXISTS teacher_escalation_notification_insert "
        "ON communications.notifications"
    )
    op.execute(f"""
        CREATE POLICY teacher_escalation_notification_insert ON communications.notifications
        FOR INSERT WITH CHECK (
            type = 'escalation'
            AND (
                EXISTS (
                    SELECT 1 FROM learning.escalations e
                    WHERE e.user_id = notifications.user_id
                      AND e.reviewer_id = app.current_user_id()
                      AND ({teacher_role_check})
                      AND e.status = 'resolved'
                )
                OR ({admin_check})
            )
        )
    """)


def downgrade() -> None:
    # Restore the previous teacher escalation policies from revision 0013.
    # The downgrade is intentionally explicit so application rollback is safe.
    op.execute(
        "DROP POLICY IF EXISTS teacher_escalation_notification_insert "
        "ON communications.notifications"
    )
    op.execute("DROP POLICY IF EXISTS teacher_escalation_message_insert ON learning.messages")
    op.execute("DROP POLICY IF EXISTS teacher_escalation_message_read ON learning.messages")
    op.execute(
        "DROP POLICY IF EXISTS teacher_escalation_conversation_read ON learning.conversations"
    )
    op.execute("DROP POLICY IF EXISTS teacher_escalation_update ON learning.escalations")
    op.execute("DROP POLICY IF EXISTS teacher_escalation_select ON learning.escalations")
    op.execute("DROP POLICY IF EXISTS teacher_assigned_profile_read ON identity.user_profiles")

    for table, policies in {
        "schools": (
            "schools_admin_manage",
            "schools_create_pending",
            "schools_read_scope",
        ),
        "teacher_applications": (
            "teacher_applications_admin_manage",
            "teacher_applications_edit_pending_own",
            "teacher_applications_create_own",
            "teacher_applications_read_scope",
        ),
        "teacher_profiles": (
            "teacher_profiles_admin_manage",
            "teacher_profiles_read_scope",
        ),
        "school_memberships": (
            "school_memberships_admin_manage",
            "school_memberships_request_own",
            "school_memberships_read_scope",
        ),
        "teacher_student_assignments": (
            "teacher_assignments_admin_manage",
            "teacher_assignments_teacher_revoke",
            "teacher_assignments_student_response",
            "teacher_assignments_request_verified_teacher",
            "teacher_assignments_read_participant",
        ),
    }.items():
        for policy in policies:
            op.execute(f"DROP POLICY IF EXISTS {policy} ON identity.{table}")

    for table in (
        "teacher_student_assignments",
        "school_memberships",
        "teacher_profiles",
        "teacher_applications",
        "schools",
    ):
        op.execute(f"ALTER TABLE identity.{table} DISABLE ROW LEVEL SECURITY")

    op.execute(
        "DROP TRIGGER IF EXISTS trg_teacher_assignment_identity_immutable "
        "ON identity.teacher_student_assignments"
    )
    op.drop_index(
        "uq_teacher_student_assignments_open_pair",
        table_name="teacher_student_assignments",
        schema="identity",
    )
    op.drop_index(
        "ix_identity_teacher_student_assignments_student_id",
        table_name="teacher_student_assignments",
        schema="identity",
    )
    op.drop_index(
        "ix_identity_teacher_student_assignments_teacher_id",
        table_name="teacher_student_assignments",
        schema="identity",
    )
    op.drop_table("teacher_student_assignments", schema="identity")
    op.drop_index(
        "ix_identity_school_memberships_user_id",
        table_name="school_memberships",
        schema="identity",
    )
    op.drop_index(
        "ix_identity_school_memberships_school_id",
        table_name="school_memberships",
        schema="identity",
    )
    op.drop_table("school_memberships", schema="identity")
    op.drop_table("teacher_profiles", schema="identity")
    op.drop_index(
        "uq_teacher_applications_open_user",
        table_name="teacher_applications",
        schema="identity",
    )
    op.drop_index(
        "ix_identity_teacher_applications_user_id",
        table_name="teacher_applications",
        schema="identity",
    )
    op.drop_table("teacher_applications", schema="identity")
    op.drop_table("schools", schema="identity")
    op.execute(
        "DROP FUNCTION IF EXISTS identity.prevent_teacher_assignment_identity_change()"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS "
        "identity.has_active_school_membership(uuid, uuid, text)"
    )

    # Restore the pre-foundation teacher profile policy from revision 0016.
    op.execute("""
        CREATE POLICY teacher_assigned_profile_read ON identity.user_profiles
        FOR SELECT
        USING (
            EXISTS (
                SELECT 1
                FROM identity.user_roles AS user_role
                WHERE user_role.user_id = app.current_user_id()
                  AND user_role.role_key = 'teacher'
                  AND user_role.revoked_at IS NULL
            )
            AND EXISTS (
                SELECT 1
                FROM learning.escalations AS escalation
                WHERE escalation.user_id = user_profiles.user_id
                  AND escalation.reviewer_id = app.current_user_id()
                  AND escalation.status IN ('in_review', 'resolved')
            )
        )
    """)

    # Restore the pre-foundation escalation policy behaviour on rollback.
    op.execute("""
        CREATE POLICY teacher_escalation_select ON learning.escalations
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.revoked_at IS NULL
                  AND (
                      ur.role_key = 'admin'
                      OR (
                          ur.role_key = 'teacher'
                          AND (
                              reviewer_id IS NULL
                              OR reviewer_id = app.current_user_id()
                          )
                      )
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_escalation_update ON learning.escalations
        FOR UPDATE
        USING (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.revoked_at IS NULL
                  AND (
                      ur.role_key = 'admin'
                      OR (
                          ur.role_key = 'teacher'
                          AND (
                              reviewer_id IS NULL
                              OR reviewer_id = app.current_user_id()
                          )
                      )
                  )
            )
        )
        WITH CHECK (
            EXISTS (
                SELECT 1 FROM identity.user_roles ur
                WHERE ur.user_id = app.current_user_id()
                  AND ur.revoked_at IS NULL
                  AND (
                      ur.role_key = 'admin'
                      OR (
                          ur.role_key = 'teacher'
                          AND reviewer_id = app.current_user_id()
                      )
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_escalation_conversation_read ON learning.conversations
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM learning.escalations e
                JOIN identity.user_roles ur ON ur.user_id = app.current_user_id()
                WHERE e.conversation_id = conversations.id
                  AND ur.role_key IN ('teacher', 'admin') AND ur.revoked_at IS NULL
                  AND (
                      ur.role_key = 'admin'
                      OR e.reviewer_id IS NULL
                      OR e.reviewer_id = app.current_user_id()
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_escalation_message_read ON learning.messages
        FOR SELECT USING (
            EXISTS (
                SELECT 1 FROM learning.escalations e
                JOIN identity.user_roles ur ON ur.user_id = app.current_user_id()
                WHERE e.conversation_id = messages.conversation_id
                  AND e.user_id = messages.user_id
                  AND ur.role_key IN ('teacher', 'admin') AND ur.revoked_at IS NULL
                  AND (
                      ur.role_key = 'admin'
                      OR e.reviewer_id IS NULL
                      OR e.reviewer_id = app.current_user_id()
                  )
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_escalation_message_insert ON learning.messages
        FOR INSERT WITH CHECK (
            role = 'assistant'
            AND EXISTS (
                SELECT 1 FROM learning.escalations e
                JOIN identity.user_roles ur ON ur.user_id = app.current_user_id()
                WHERE e.conversation_id = messages.conversation_id
                  AND e.user_id = messages.user_id
                  AND ur.role_key IN ('teacher', 'admin') AND ur.revoked_at IS NULL
                  AND (ur.role_key = 'admin' OR e.reviewer_id = app.current_user_id())
                  AND e.status = 'resolved'
            )
        )
    """)
    op.execute("""
        CREATE POLICY teacher_escalation_notification_insert ON communications.notifications
        FOR INSERT WITH CHECK (
            type = 'escalation'
            AND EXISTS (
                SELECT 1 FROM learning.escalations e
                JOIN identity.user_roles ur ON ur.user_id = app.current_user_id()
                WHERE e.user_id = notifications.user_id
                  AND ur.role_key IN ('teacher', 'admin') AND ur.revoked_at IS NULL
                  AND (ur.role_key = 'admin' OR e.reviewer_id = app.current_user_id())
                  AND e.status = 'resolved'
            )
        )
    """)
