# GilaniAI Continuous Quality & Security Gates (QUALITY_GATES.md)

**Classification:** Engineering Standard & CI Enforcement  
**Document Owner:** DevSecOps Engineer & Test Automation Lead  
**Applicability:** All Branches, Pull Requests, and Release Candidates

---

## 1. Quality Gates Pipeline Overview

GilaniAI enforces automated quality and security checks on every pull request and commit:

```
[ Developer Push ]
       │
       ▼
┌────────────────────────────────────────────────────────────────────────┐
│  Stage 1: Code Quality & Static Analysis                               │
│  - Ruff Linting (`ruff check`)               -> 0 Errors, 0 Warnings   │
│  - Code Formatting (`ruff format --check`)   -> 100% Compliant         │
│  - Strict Python Type Check (`pyright`)      -> 0 Errors, 0 Warnings   │
│  - TypeScript Type Check (`tsc --noEmit`)    -> 0 Errors               │
│  - Web & Site ESLint (`pnpm lint`)           -> 0 Errors               │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│  Stage 2: Deterministic Unit & Contract Test Suite                     │
│  - Python Unit & API Tests (`pytest -q`)     -> 100% Pass, 0 Warnings  │
│  - Vitest React & Server Function Tests      -> 100% Pass, 0 Failures  │
│  - OpenAPI Schema Validation                 -> Zero Contract Drift    │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│  Stage 3: Integration & Multi-Tenant Isolation (Nightly / Release)     │
│  - Live PostgreSQL (pgvector) Container      -> RLS Isolation Verified │
│  - Redis Container                           -> Rate Limiting Verified │
│  - Alembic Migrations Drill                  -> Upgrade & Downgrade OK │
│  - Secret Scanner (`gitleaks`)               -> 0 Credentials Detected │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
                                   ▼
[ Merge / Release Approval Granted ]
```

---

## 2. Mandatory Gate Criteria

| Gate Number | Gate Name             | Tool / Command                                       | Pass Threshold        | Blocking |
| :---------- | :-------------------- | :--------------------------------------------------- | :-------------------- | :------- |
| **GATE-01** | Python Linting        | `uv run ruff check src/ alembic/`                    | 0 errors, 0 warnings  | **YES**  |
| **GATE-02** | Python Formatting     | `uv run ruff format src/ alembic/ --check`           | 0 unformatted files   | **YES**  |
| **GATE-03** | Python Type Analysis  | `uv run pyright src/`                                | 0 errors, 0 warnings  | **YES**  |
| **GATE-04** | Backend Test Suite    | `uv run pytest src/tests -q`                         | 100% pass, 0 warnings | **YES**  |
| **GATE-05** | TypeScript Type Check | `pnpm --filter web exec tsc --noEmit`                | 0 errors              | **YES**  |
| **GATE-06** | Frontend Linting      | `pnpm --filter web run lint`                         | 0 errors              | **YES**  |
| **GATE-07** | Frontend Unit Tests   | `pnpm test` (vitest)                                 | 100% pass             | **YES**  |
| **GATE-08** | Astro Site Build      | `pnpm --filter site run build`                       | Exits with code 0     | **YES**  |
| **GATE-09** | React Web Build       | `pnpm --filter web run build`                        | Exits with code 0     | **YES**  |
| **GATE-10** | Lockfile Integrity    | `uv lock --check` & `pnpm install --frozen-lockfile` | Strict match          | **YES**  |

---

## 3. Exception & Waiver Policy

In rare circumstances where a temporary exception is required (e.g. an upstream third-party SDK deprecation waiting on an vendor patch):

1. **Formal Entry**: The exception must be logged in `SECURITY_EXCEPTIONS.md` with:
   - Exception ID.
   - Component affected.
   - Technical justification.
   - Mitigating controls.
   - Owner.
   - Strict expiry date (maximum 30 days).
2. **Approval**: An exception requires written approval from the Principal Security Engineer and Tech Lead.
3. **No Blanket Waivers**: Blanket waivers for authorization, RLS, payment validation, or token verification are strictly prohibited.
