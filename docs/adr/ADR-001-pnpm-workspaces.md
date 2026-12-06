# ADR-001: Use pnpm workspaces as the JavaScript package manager

**Status:** Accepted  
**Date:** 2026-11-28  
**Deciders:** Olise  
**Migration phase:** Phase 1 — Monorepo Foundation

## Context

The original GilaniAI repository used npm (evidenced by `package-lock.json`). The monorepo migration requires a package manager that supports multiple workspace packages in a single repository.

## Decision

Use **pnpm workspaces** (version 12.21.0) as the JavaScript package manager.

## Rationale

- pnpm provides native workspace support with `pnpm-workspace.yaml`.
- pnpm is significantly more storage-efficient than npm due to hard-linked store.
- pnpm enforces strict dependency hoisting rules, reducing phantom dependency bugs.
- Turborepo integrates directly with pnpm workspaces for task orchestration.
- pnpm supports `--frozen-lockfile` for reproducible CI installs.

## Consequences

- `package-lock.json` is deleted; `pnpm-lock.yaml` is the single lockfile.
- All contributors must use pnpm (documented in CONTRIBUTING.md).
- CI uses `pnpm/action-setup` and `pnpm install --frozen-lockfile`.
- npm and yarn are not permitted in this repository.
