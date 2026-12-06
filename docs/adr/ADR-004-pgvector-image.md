# ADR-004: Use pgvector/pgvector as the local PostgreSQL image

**Status:** Accepted  
**Date:** 2026-11-28  
**Deciders:** Olise  
**Migration phase:** Phase 1 — Monorepo Foundation

## Context

The approved architecture requires PostgreSQL with the pgvector extension for vector-similarity search (768-dimensional embeddings). A local development Docker image must include both.

## Decision

Use **`pgvector/pgvector:0.8.0-pg17`** as the local PostgreSQL Docker image.

## Rationale

- The official `pgvector/pgvector` image pre-installs the pgvector extension.
- pgvector 0.8.x supports both IVFFlat and HNSW indexes (required for future benchmarking per architecture decision).
- PostgreSQL 17 is the current stable release.
- The existing local container (`pgvector`) was already running on `127.0.0.1:5433` using `pgvector/pgvector:0.8.7-pg19`; the Compose service is consistent with that setup.
- Port 5433 is used (not 5432) to avoid conflicts with other local PostgreSQL instances.

## Constraints

- Local PostgreSQL is **not** the production database. The production database is Supabase PostgreSQL (retained until database-host migration gate).
- Do not connect to or modify the production database from local development.
- Alembic migrations will target only the local database until Phase 2 baseline is established and approved.

## Consequences

- `docker/postgres/init.sql` enables the `vector` extension and creates the `gilani_runtime` role on first start.
- Named volume `gilani_pgvector_data` persists data across container restarts.
- Connection string uses port 5433 (`127.0.0.1:5433`).
