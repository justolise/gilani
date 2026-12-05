# ADR-002: Use Turborepo for JavaScript task orchestration

**Status:** Accepted  
**Date:** 2026-11-28  
**Deciders:** Olise  
**Migration phase:** Phase 1 — Monorepo Foundation

## Context

The monorepo contains multiple JavaScript/TypeScript applications (`apps/site`, `apps/web`) with shared packages. Task execution (build, dev, lint, test) needs to be coordinated across workspace packages while respecting dependency order.

## Decision

Use **Turborepo** (version 2.11.x) for JavaScript task orchestration, configured in `turbo.json`.

## Rationale

- Turborepo provides incremental builds and task caching based on file hashes.
- It integrates natively with pnpm workspaces.
- Filter syntax (`--filter=site --filter=web`) allows precise targeting of specific apps.
- The existing `turbo.json` was already present in the repository.
- Turborepo is already a devDependency in the root `package.json`.

## Critical constraint

The default `pnpm build` command **must only target `apps/site` and `apps/web`**.  
The legacy application (`src/`) must never enter the default build graph — its production build requires 6 GB RAM and can freeze the development machine.

This is enforced by: `pnpm exec turbo run build --filter=site --filter=web`.

## Consequences

- `turbo.json` defines canonical task shapes (build, dev, lint, test, typecheck).
- The legacy build is only available via `pnpm build:legacy` (explicit opt-in).
- CI uses targeted Turbo filters, never `turbo run build` without filter.
- Python tasks (API) are outside Turbo scope and run via uv directly.
