"""Bind privileged worker roles only to a dedicated login identity.

Revision ID: 0041_worker_login_isolation
Revises: 0040_deletion_lifecycle_rls
"""

from collections.abc import Sequence

from alembic import op

from api.core.config import settings

revision: str = "0041_worker_login_isolation"
down_revision: str | Sequence[str] | None = "0040_deletion_lifecycle_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    worker_login = settings.outbox_worker_login_role.strip()
    if not worker_login and settings.environment.lower() in {"staging", "production", "prod"}:
        raise RuntimeError(
            "OUTBOX_WORKER_LOGIN_ROLE must be configured before staging/production migrations."
        )
    op.execute(
        """
        DO $$
        DECLARE
            worker_role text;
            member_role text;
            granted_role text;
            worker_role_oid oid;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
                RAISE EXCEPTION 'Required gilani_runtime database role does not exist';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_roles
                WHERE rolname = 'gilani_runtime'
                  AND (
                      rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb
                      OR rolreplication OR rolinherit
                  )
            ) THEN
                RAISE EXCEPTION
                    'gilani_runtime must be non-inheriting, non-admin and NOBYPASSRLS';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_class AS tbl
                JOIN pg_namespace AS ns ON ns.oid = tbl.relnamespace
                JOIN pg_roles AS table_owner ON table_owner.oid = tbl.relowner
                WHERE NOT table_owner.rolsuper
                  AND NOT table_owner.rolcreaterole
                  AND NOT table_owner.rolbypassrls
                  AND pg_has_role(table_owner.oid, 'gilani_runtime', 'MEMBER')
                  AND tbl.relkind IN ('r', 'p')
                  AND ns.nspname IN (
                      'identity', 'learning', 'knowledge', 'commerce',
                      'communications', 'analytics', 'audit'
                  )
            ) THEN
                RAISE EXCEPTION
                    'gilani_runtime must not own tables protected by account-deletion RLS';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM pg_namespace AS ns
                JOIN pg_roles AS schema_owner ON schema_owner.oid = ns.nspowner
                WHERE NOT schema_owner.rolsuper
                  AND NOT schema_owner.rolcreaterole
                  AND NOT schema_owner.rolbypassrls
                  AND pg_has_role(schema_owner.oid, 'gilani_runtime', 'MEMBER')
                  AND ns.nspname IN (
                      'identity', 'learning', 'knowledge', 'commerce',
                      'communications', 'analytics', 'audit'
                  )
            ) OR EXISTS (
                SELECT 1
                FROM pg_database
                WHERE datname = current_database()
                  AND datdba = (SELECT oid FROM pg_roles WHERE rolname = 'gilani_runtime')
            ) THEN
                RAISE EXCEPTION
                    'gilani_runtime must not own protected schemas or the application database';
            END IF;

            FOREACH worker_role IN ARRAY ARRAY[
                'gilani_outbox_worker',
                'gilani_account_deletion_worker'
            ] LOOP
                SELECT oid INTO worker_role_oid
                FROM pg_roles
                WHERE rolname = worker_role;
                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Required worker role % does not exist', worker_role;
                END IF;

                -- Remove every member of these roles. Only the dedicated login
                -- configured below may assume either worker role.
                FOR member_role IN
                    SELECT member.rolname
                    FROM pg_auth_members membership
                    JOIN pg_roles member ON member.oid = membership.member
                    WHERE membership.roleid = worker_role_oid
                LOOP
                    EXECUTE format('REVOKE %I FROM %I', worker_role, member_role);
                END LOOP;

                -- Worker roles themselves must not inherit or SET any other role.
                FOR granted_role IN
                    SELECT granted.rolname
                    FROM pg_auth_members membership
                    JOIN pg_roles granted ON granted.oid = membership.roleid
                    WHERE membership.member = worker_role_oid
                LOOP
                    EXECUTE format('REVOKE %I FROM %I', granted_role, worker_role);
                END LOOP;

                EXECUTE format(
                    'ALTER ROLE %I NOLOGIN NOINHERIT NOBYPASSRLS ' ||
                    'NOCREATEROLE NOCREATEDB',
                    worker_role
                );
                IF EXISTS (
                    SELECT 1
                    FROM pg_roles
                    WHERE rolname = worker_role
                      AND (rolsuper OR rolreplication)
                ) THEN
                    RAISE EXCEPTION
                        'Worker role % must not have SUPERUSER or REPLICATION',
                        worker_role;
                END IF;
            END LOOP;

            IF EXISTS (
                SELECT 1
                FROM pg_auth_members AS membership
                WHERE membership.member = (
                    SELECT oid FROM pg_roles WHERE rolname = 'gilani_runtime'
                )
            ) THEN
                RAISE EXCEPTION
                    'gilani_runtime must not be a member of other PostgreSQL roles';
            END IF;
        END $$;
        """
    )
    if worker_login:
        if worker_login == "gilani_runtime":
            raise RuntimeError("OUTBOX_WORKER_LOGIN_ROLE must not be gilani_runtime.")
        quoted = op.get_bind().dialect.identifier_preparer.quote(worker_login)
        op.execute(
            f"""
            DO $$
            DECLARE
                can_login boolean;
                is_superuser boolean;
                bypass_rls boolean;
                can_inherit boolean;
                can_create_roles boolean;
                can_create_db boolean;
                can_replicate boolean;
                worker_login_oid oid;
            BEGIN
                SELECT oid, rolcanlogin, rolsuper, rolbypassrls, rolinherit,
                       rolcreaterole, rolcreatedb, rolreplication
                INTO worker_login_oid, can_login, is_superuser, bypass_rls,
                     can_inherit, can_create_roles, can_create_db, can_replicate
                FROM pg_roles
                WHERE rolname = '{worker_login.replace("'", "''")}';

                IF NOT FOUND THEN
                    RAISE EXCEPTION 'Configured outbox worker login role does not exist';
                END IF;
                IF EXISTS (
                    SELECT 1
                    FROM pg_class AS tbl
                    JOIN pg_namespace AS ns ON ns.oid = tbl.relnamespace
                    WHERE tbl.relowner = worker_login_oid
                      AND tbl.relkind IN ('r', 'p')
                      AND ns.nspname IN (
                          'identity', 'learning', 'knowledge', 'commerce',
                          'communications', 'analytics', 'audit'
                      )
                ) OR EXISTS (
                    SELECT 1
                    FROM pg_namespace
                    WHERE nspowner = worker_login_oid
                      AND nspname IN (
                          'identity', 'learning', 'knowledge', 'commerce',
                          'communications', 'analytics', 'audit'
                      )
                ) OR EXISTS (
                    SELECT 1
                    FROM pg_database
                    WHERE datname = current_database()
                      AND datdba = worker_login_oid
                ) THEN
                    RAISE EXCEPTION
                        'Worker login must not own protected database objects';
                END IF;
                IF NOT can_login OR is_superuser OR bypass_rls OR can_inherit
                   OR can_create_roles OR can_create_db OR can_replicate
                   OR EXISTS (
                       SELECT 1 FROM pg_auth_members
                       WHERE member = worker_login_oid
                          OR (
                              roleid = worker_login_oid
                              AND member <> (
                                  SELECT oid FROM pg_roles WHERE rolname = current_user
                              )
                          )
                   )
                   OR '{worker_login.replace("'", "''")}' = current_user
                   OR '{worker_login.replace("'", "''")}' = session_user
                   OR (
                       EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime')
                       AND pg_has_role(
                           'gilani_runtime',
                           '{worker_login.replace("'", "''")}',
                           'MEMBER'
                       )
                   ) THEN
                    RAISE EXCEPTION
                        'Worker login must be isolated, non-admin, NOINHERIT and NOBYPASSRLS';
                END IF;
                EXECUTE 'GRANT gilani_outbox_worker TO {quoted}';
                EXECUTE 'GRANT gilani_account_deletion_worker TO {quoted}';
            END $$;
            """
        )


def downgrade() -> None:
    # Deliberately revoke all worker-role memberships. Restoring the old
    # migration-time grant would reintroduce the API/worker identity ambiguity.
    op.execute(
        """
        DO $$
        DECLARE
            worker_role text;
            member_role text;
        BEGIN
            FOREACH worker_role IN ARRAY ARRAY[
                'gilani_outbox_worker',
                'gilani_account_deletion_worker'
            ] LOOP
                FOR member_role IN
                    SELECT member.rolname
                    FROM pg_auth_members membership
                    JOIN pg_roles granted ON granted.oid = membership.roleid
                    JOIN pg_roles member ON member.oid = membership.member
                    WHERE granted.rolname = worker_role
                LOOP
                    EXECUTE format('REVOKE %I FROM %I', worker_role, member_role);
                END LOOP;
            END LOOP;
        END $$;
        """
    )
