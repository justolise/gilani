# GilaniAI — Production Readiness Checklist

Last updated: 2026-12-06

## 1. Automated Code & Quality Gates (Verified Locally)

- [x] **`apps/api` formatting**: `ruff format --check src alembic` (`150 files already formatted`)
- [x] **`apps/api` linting**: `ruff check src alembic` (`All checks passed!`)
- [x] **`apps/api` typecheck**: `pyright --pythonpath .venv/bin/python src` (`0 errors, 0 warnings`)
- [x] **`apps/api` unit tests**: `pytest src/tests -q --tb=short` (`192 passed, 1 skipped`)
- [x] **`apps/web` typecheck**: `pnpm --filter web exec tsc --noEmit` (`0 errors`)
- [x] **`apps/web` lint**: `pnpm --filter web run lint` (`0 errors, 0 warnings`)
- [x] **`apps/site` content sync**: `astro sync` (`Synced content`)
- [x] **API ASGI concurrency benchmark**: `scripts/load_benchmark.py` (`0` errors across `900` requests)

## 2. Security & Resilience Controls (Verified)

- [x] Redis outage fails closed (`503`) in `production` without process-local `_memory_counters`
- [x] `/readyz` reports `503` `"degraded"` if PostgreSQL or Redis is unavailable or unconfigured
- [x] M-Pesa callback enforces secret token (no bypass on omitted token), IP/CIDR allowlist, and Daraja STK status verification
- [x] Onboarding enforces 18+ age check or parent/guardian consent for under-18 students
- [x] Legacy `src/server/*` and `src/fns/*` removed from repository

## 3. Staging / Pre-Release Gates (Must Pass Before Production Cutover)

- [ ] **PostgreSQL RLS Integration Suite**: Run [`test_rls_isolation.py`](file:///home/elly/projects/gilani/apps/api/src/tests/integration/test_rls_isolation.py) against live PostgreSQL (`port 5433` or staging DB) so it is not skipped
- [ ] **Playwright E2E & Responsive Run**: Install `@playwright/test` and run [`smoke.spec.ts`](file:///home/elly/projects/gilani/apps/web/e2e/smoke.spec.ts) across `1440×900`, `768×1024`, `390×844`, and `320×568`
- [ ] **Production Builds**: Run `pnpm --filter site run build` and `pnpm --filter web run build` in CI/local
- [ ] **Environment & Secrets Audit**: Verify `ENVIRONMENT=production`, `MPESA_CALLBACK_SECRET`, `MPESA_ALLOWED_IPS`, `REDIS_URL`, `DATABASE_URL`, `GEMINI_API_KEY`, and `RESEND_API_KEY` are set in production secrets manager
- [ ] **Live Lighthouse Audit**: Run Lighthouse Mobile & Desktop against deployed `apps/site` and `apps/web`
