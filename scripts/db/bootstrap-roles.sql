-- GilaniAI database role bootstrap (stage 1 only).
--
-- Run exactly once, before Alembic migration 0041, with a trusted database
-- administrator after taking a verified backup. Do not rerun after 0041: the
-- worker login intentionally gains memberships during that migration.
-- This script creates login/group roles and membership only.
-- It deliberately does NOT transfer schema/table ownership or grant table DML.
--
-- Login passwords must be configured separately with psql's interactive
-- \password command or the database provider's secure credential workflow.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
        RAISE EXCEPTION 'gilani_runtime must exist before role bootstrap';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_owner') THEN
        CREATE ROLE gilani_owner
            NOLOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
            NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_migrator') THEN
        CREATE ROLE gilani_migrator
            LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
            NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_api') THEN
        CREATE ROLE gilani_api
            LOGIN INHERIT NOSUPERUSER NOBYPASSRLS
            NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_worker_login') THEN
        CREATE ROLE gilani_worker_login
            LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS
            NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$$;

-- Normalize attributes even if one of these roles already existed.
-- Omit NOSUPERUSER / NOREPLICATION from ALTER ROLE so non-superuser
-- CREATEROLE administrators (e.g. Supabase postgres) can run this script;
-- the invariant check below still enforces rolsuper = false and
-- rolreplication = false.
ALTER ROLE gilani_owner
    NOLOGIN NOINHERIT NOBYPASSRLS
    NOCREATEDB NOCREATEROLE;

ALTER ROLE gilani_migrator
    LOGIN NOINHERIT NOBYPASSRLS
    NOCREATEDB NOCREATEROLE;

ALTER ROLE gilani_api
    LOGIN INHERIT NOBYPASSRLS
    NOCREATEDB NOCREATEROLE;

ALTER ROLE gilani_worker_login
    LOGIN NOINHERIT NOBYPASSRLS
    NOCREATEDB NOCREATEROLE;

ALTER ROLE gilani_runtime
    NOLOGIN NOINHERIT NOBYPASSRLS
    NOCREATEDB NOCREATEROLE;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM pg_roles
        WHERE rolname IN (
            'gilani_owner',
            'gilani_migrator',
            'gilani_api',
            'gilani_worker_login',
            'gilani_runtime'
        )
          AND (rolsuper OR rolreplication)
    ) THEN
        RAISE EXCEPTION 'Application roles must not have SUPERUSER or REPLICATION';
    END IF;
END
$$;

-- API inherits only the privileges explicitly granted to gilani_runtime.
GRANT gilani_runtime TO gilani_api;

-- The migrator may SET ROLE gilani_owner for future object DDL, but does not
-- inherit owner privileges in ordinary sessions.
GRANT gilani_owner TO gilani_migrator;

-- Ensure the dedicated worker login is isolated before Alembic 0041 grants
-- its two worker memberships. Do not grant worker roles here.
DO $$
DECLARE
    worker_login_oid oid;
    current_user_oid oid;
BEGIN
    SELECT oid INTO worker_login_oid
    FROM pg_roles
    WHERE rolname = 'gilani_worker_login';

    SELECT oid INTO current_user_oid
    FROM pg_roles
    WHERE rolname = current_user;

    IF EXISTS (
        SELECT 1
        FROM pg_auth_members
        WHERE member = worker_login_oid
           OR (roleid = worker_login_oid AND member <> current_user_oid)
    ) THEN
        RAISE EXCEPTION
            'gilani_worker_login must have no role memberships before migration 0041';
    END IF;
END
$$;

-- Explicit CONNECT grants; no schema or table privileges are granted here.
DO $$
BEGIN
    EXECUTE format(
        'GRANT CONNECT ON DATABASE %I TO gilani_api, gilani_migrator, gilani_worker_login',
        current_database()
    );
END
$$;

COMMIT;
