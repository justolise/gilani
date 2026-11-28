# ADR-003: Use uv for Python dependency management

**Status:** Accepted  
**Date:** 2026-11-28  
**Deciders:** Olise  
**Migration phase:** Phase 1 — Monorepo Foundation

## Context

The FastAPI backend (`apps/api`) requires a Python dependency manager. The architecture baseline approves Python/FastAPI but deferred the specific tooling choice to implementation verification.

## Decision

Use **uv** (version 0.13.4) for Python dependency management in `apps/api`.

## Rationale

- uv is significantly faster than pip for dependency resolution and installation.
- uv supports `uv.lock` for reproducible, locked dependency installs.
- `uv sync --locked` is the CI-safe equivalent of `pnpm install --frozen-lockfile`.
- `uv run` executes commands in the project virtual environment without activation scripts.
- uv supports `pyproject.toml` (PEP 517/518 standard).
- `uv lock --check` validates lockfile consistency in CI.

## Consequences

- `pyproject.toml` and `uv.lock` are the authoritative Python dependency files.
- pip must not be used to install dependencies into the project venv.
- CI uses `pip install uv` to bootstrap uv, then `uv sync --locked` for the project.
- The virtual environment (`.venv/`) is gitignored.
- Python version is pinned in `apps/api/.python-version` (3.12).
