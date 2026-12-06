# GilaniAI — Performance Report

Last updated: 2026-12-06

This report records **directly observed** bundle measurements and in-process ASGI concurrency benchmarks. Live production Lighthouse scores and staged network load tests against hosted PostgreSQL/Redis remain to be run against the deployed staging environment.

---

## 1. Frontend Bundle Analysis (`apps/web`)

Observed from existing build artifacts in [`apps/web/dist/index.html`](file:///home/elly/projects/gilani/apps/web/dist/index.html) and `apps/web/dist/assets/*.js`:

- **Initial Entry Shell**:
  - `index-BgbB1Hux.js` (`322K` raw)
  - `rolldown-runtime-XKyaHtl9.js`
  - `react-DlmbjZJV.js`
  - `index-B7UNH2Tz.css`
- **Dynamically Code-Split Feature Chunks** (loaded only when routes/features are visited):
  - `src-6nxLQ_-O.js` (`1012K` raw — `jsxgraph`)
  - `esm-BVaTQFGa.js` (`953K` raw)
  - `StreamingMarkdown-Dlqvi7xE.js` (`782K` raw)
  - `chunk-KEIR6QF5-DUKUsSFs.js` (`647K` raw)
  - `cytoscape.esm-DaJm_o37.js` (`425K` raw)
  - `smiles-drawer.min-BgWPxF7l.js` (`187K` raw)
  - Admin, Teacher, and Tutor pages are lazy-loaded via `React.lazy(...)` in [`App.tsx`](file:///home/elly/projects/gilani/apps/web/src/App.tsx).

---

## 2. API ASGI Concurrency & Latency Benchmark (`apps/api`)

Executed via [`load_benchmark.py`](file:///home/elly/projects/gilani/apps/api/scripts/load_benchmark.py) (`httpx.ASGITransport` against FastAPI `app` with stubbed async DB and mocked Redis):

| Endpoint                  | Requests | Concurrency | Errors | Throughput (req/s) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
| :------------------------ | -------: | ----------: | -----: | -----------------: | -------: | -------: | -------: | -------: |
| `GET /healthz`            |      300 |          30 |      0 |              647.6 |    24.54 |    96.99 |    99.80 |   100.34 |
| `GET /readyz`             |      200 |          25 |      0 |              192.9 |    98.26 |   205.74 |   271.01 |   273.08 |
| `GET /v1/payments/plans`  |      200 |          25 |      0 |              288.3 |    61.28 |   162.10 |   164.62 |   165.08 |
| `GET /v1/quizzes/options` |      200 |          25 |      0 |              115.0 |   174.56 |   336.63 |   351.20 |   353.83 |

### Pending Staging Measurements

- Live Lighthouse (Mobile & Desktop) against deployed `apps/site` and `apps/web`.
- Live end-to-end load test against real PostgreSQL + Redis + Gemini/Daraja staging endpoints.
