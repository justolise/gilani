# GilaniAI Initial Quality Assurance Audit Report (QA_AUDIT.md)

**Audit Date:** November 2026  
**Auditor:** Senior QA Architect & Test Automation Lead  
**Audit Target:** Monorepo commit `9ba8592`  
**Scope:** Automated Test Execution, Code Coverage, Deprecations, Linters, Type Checkers, and CI Pipelines

---

## 1. Executive Summary & Test Audit Results

An exhaustive audit of all existing automated test suites was performed across the backend and frontend codebases:

### Test Execution Summary

- **Backend Test Suite (`apps/api/src/tests`)**:
  - **178 Passed, 1 Skipped, 0 Warnings** (pytest execution duration: ~15-20s).
  - Skipped test: `src/tests/integration/test_rls_isolation.py:73` (requires live PostgreSQL container running on port 5433).
  - **Deprecation Warnings**: All Starlette and mock coroutine warnings resolved.
- **Frontend & Legacy Unit Suite (`vitest`)**:
  - **47 Passed across 4 test files, 0 Failed** (vitest duration: ~6.1s).
  - Tests verify rate limit constants, AI message pruning, prompt guards, anti-buffering SSE headers, and Markdown/KaTeX rendering.
- **Static Analysis & Linters**:
  - `uv run ruff check src/ alembic/`: **0 errors, 0 warnings** across 146 files.
  - `uv run ruff format src/ alembic/ --check`: **100% formatted**.
  - `uv run pyright src/`: **0 errors, 0 warnings, 0 informations**.

---

## 2. Quality Assurance Gaps Register

### QA-01: End-to-End (E2E) Browser Test Suite Not Yet Implemented

- **Component**: Testing Infrastructure / Frontend
- **Severity**: **HIGH**
- **Status**: **NOT IMPLEMENTED**
- **Description**: While unit and API integration tests are comprehensive, there is no Playwright or Cypress suite running in CI to execute end-to-end browser user journeys (e.g., student logs in $\to$ navigates to chat $\to$ streams AI answer $\to$ generates quiz $\to$ initiates payment).
- **Quality Impact**: Regressions in frontend state management, browser rendering, or client API contracts could reach staging undetected.
- **Remediation**: Establish a Playwright testing framework under `tests/e2e/` executing against the Vite development server and mock API.
- **Required Test**: End-to-end smoke test covering student authentication, chat streaming, and quiz generation.

---

### QA-02: Live PostgreSQL & Redis Integration Tests Not Run in Default CI Job

- **Component**: `.github/workflows/ci.yml`
- **Severity**: **MEDIUM**
- **Status**: **PARTIALLY IMPLEMENTED**
- **Description**: The CI workflow runs unit tests, but does not spin up Docker service containers for PostgreSQL (pgvector) and Redis during the API test step. Consequently, `test_rls_isolation.py` is skipped in CI.
- **Quality Impact**: Schema drift or Row-Level Security policy regressions on live PostgreSQL are not caught automatically by pull requests.
- **Remediation**: Add `services: postgres: image: pgvector/pgvector:pg16, redis: image: redis:7-alpine` to the `api` job in `ci.yml`.
- **Required Test**: CI run logs demonstrating execution and pass of `test_rls_isolation.py`.

---

### QA-03: AI Golden Dataset Automated Evaluation Not Integrated into CI Pipeline

- **Component**: `apps/api/src/api/ai/evals/`
- **Severity**: **MEDIUM**
- **Status**: **PARTIALLY IMPLEMENTED**
- **Description**: Golden evaluation sets and evaluator scripts exist in the repository (`golden_set.py`, `evaluator.py`), but are not automatically executed on prompt or AI provider updates.
- **Quality Impact**: Prompt modifications could cause regressions in pedagogical tone, mathematical reasoning, or curriculum adherence without automated notification.
- **Remediation**: Create a dedicated evaluation test script executed as a scheduled or manual GitHub Action workflow.
- **Required Test**: Automated run scoring the golden set against defined accuracy and safety thresholds.

---

### QA-04: Lack of Automated OpenAPI Client Drift Detection

- **Component**: `apps/web/src/api/`
- **Severity**: **LOW**
- **Status**: **IMPLEMENTED BUT UNVERIFIED**
- **Description**: The web app contains a generated `schema.d.ts`, but CI does not automatically generate TypeScript contracts from FastAPI's OpenAPI schema and assert `git diff --exit-code`.
- **Quality Impact**: Backend schema changes could silently break frontend TypeScript consumers without CI noticing.
- **Remediation**: Add a CI step that runs `openapi-typescript` against `http://localhost:8000/openapi.json` and fails if drift occurs.
- **Required Test**: CI test asserting zero drift between backend OpenAPI specification and frontend types.

---

## 3. Initial QA Finding Classification Summary

| Finding ID | Title                                          | Severity | Current Status             |
| :--------- | :--------------------------------------------- | :------- | :------------------------- |
| **QA-01**  | E2E Browser Testing Framework (Playwright)     | HIGH     | NOT IMPLEMENTED            |
| **QA-02**  | Live PostgreSQL + pgvector Service in CI       | MEDIUM   | PARTIALLY IMPLEMENTED      |
| **QA-03**  | Automated AI Golden Dataset Evaluation in CI   | MEDIUM   | PARTIALLY IMPLEMENTED      |
| **QA-04**  | Automated OpenAPI Client Drift Detection in CI | LOW      | IMPLEMENTED BUT UNVERIFIED |
