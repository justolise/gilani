-- GilaniAI local PostgreSQL initialization
-- Runs once on first container start (via docker-entrypoint-initdb.d).
-- Creates the application database roles and enables the pgvector extension.

-- Enable pgvector
CREATE EXTENSION IF NOT EXISTS vector;

-- Create runtime role (least-privilege; no login by default for the role itself)
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'gilani_runtime') THEN
    CREATE ROLE gilani_runtime NOINHERIT;
  END IF;
END;
$$;

-- Grant the app user the runtime role
-- gilani_app was created as the POSTGRES_USER / superuser for local dev.
-- In production, gilani_app maps to a least-privilege runtime credential.
GRANT gilani_runtime TO gilani_app;

-- Confirm
SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';
