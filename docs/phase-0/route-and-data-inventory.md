# GilaniAI Phase 0 — Route, Data Access & Contract Inventory

**Date:** 29 November 2026  
**Branch:** `migration/monorepo-foundation`  
**Related Issues:** `#1`, `#2`, `#3`, `#4`, `#5`

---

## 1. Legacy Application Route & Server Function Inventory (`Issue #2`)

### 1.1 API Routes (`src/routes/api/`)

| Route File                                       | Purpose                        | Target FastAPI Endpoint                 |
| ------------------------------------------------ | ------------------------------ | --------------------------------------- |
| `src/routes/api/health.ts`                       | Health check                   | `GET /healthz`, `GET /readyz`           |
| `src/routes/api/chat.ts`                         | AI tutoring SSE stream         | `POST /v1/chat`                         |
| `src/routes/api/stream-test.ts`                  | Stream diagnostic route        | Dev-only / retire                       |
| `src/routes/api/tutor/threads.ts`                | Thread listing                 | `GET /v1/threads`                       |
| `src/routes/api/mpesa/initiate.ts`               | M-Pesa STK Push initiation     | `POST /v1/billing/mpesa/initiate`       |
| `src/routes/api/mpesa/callback.ts`               | Safaricom M-Pesa callback      | `POST /v1/mpesa/callback`               |
| `src/routes/api/mpesa/stuck-payments-check.ts`   | Pending payment reconciliation | Arq scheduled job + admin trigger       |
| `src/routes/api/mpesa/sandbox-curl.ts`           | Sandbox helper                 | Dev-only / retire                       |
| `src/routes/api/newsletter/subscribe.ts`         | Newsletter subscription        | `POST /v1/newsletter/subscribe`         |
| `src/routes/api/newsletter/send.ts`              | Newsletter broadcast           | `POST /v1/admin/newsletter/send`        |
| `src/routes/api/notifications/email.ts`          | Transactional email            | Internal outbox + Arq worker            |
| `src/routes/api/notifications/digest.ts`         | Notification digest            | Arq scheduled job                       |
| `src/routes/api/notifications/push-subscribe.ts` | Web Push subscription          | `POST /v1/notifications/push-subscribe` |
| `src/routes/api/notifications/push-send.ts`      | Web Push delivery              | Internal outbox + Arq worker            |
| `src/routes/api/settings/events.ts`              | Settings events                | `GET/POST /v1/me` / analytics           |

### 1.2 Server Function Modules (`src/fns/`)

- `auth-actions.server-fns.ts` → `GET/PATCH /v1/me`, `POST /v1/me/delete-request`, `POST /v1/me/delete-confirm`
- `tutor.server-fns.ts` → `GET/POST /v1/threads`, `GET/PATCH/DELETE /v1/threads/{id}`, `POST /v1/chat/{id}/retry`
- `notes.server-fns.ts` + `notes/process-chunks-client.ts` → `POST /v1/notes`, `POST /v1/uploads`, Arq ingestion jobs
- `quiz.server-fns.ts` → `POST /v1/quizzes/generate`, `GET /v1/quizzes`, `POST /v1/quizzes/{id}/attempt`
- `planner.server-fns.ts` → `POST /v1/planner/generate`, `GET /v1/planner`, `PATCH /v1/planner/items/{id}`
- `teacher.server-fns.ts` → `GET/POST/PATCH /v1/escalations`
- `rate-limit.server-fns.ts` → Redis sliding-window counters + `GET/PUT /v1/admin/rate-limits`
- `settings.server-fns.ts` → `GET/PATCH /v1/me`
- `admin.server-fns.ts` → `GET/PATCH /v1/admin/users`, `/v1/admin/feedback`, `/v1/admin/messages`, `/v1/admin/payments`
- `contact.server-fns.ts` → `POST /v1/contact`, `GET /v1/admin/contact`

---

## 2. Supabase Coupling Audit (`src/`)

Total `.from()`, `.rpc()`, `.auth.`, `.storage` call sites detected in `src/`: **290**.

### 2.1 Tables Referenced in `src/`

`audit_logs`, `contact_messages`, `conversations`, `escalations`, `global_note_chunks`, `global_notes`, `message_feedback`, `messages`, `newsletter_subscribers`, `note_chunks`, `notes`, `notification_logs`, `notifications`, `payments`, `profiles`, `quiz_attempts`, `quizzes`, `rate_limits`, `study_plans`, `user_roles`.

### 2.2 RPCs & Storage Buckets Referenced in `src/`

- **RPCs:** `increment_topup_tokens`, `match_global_note_chunks`, `match_note_chunks`, `upsert_rate_limit`
- **Storage Buckets:** `chat-attachments`

---

## 3. Contract Freeze (`Issue #4`)

- **API Prefix:** `/v1` for all business endpoints; `/healthz` (liveness) and `/readyz` (readiness) at root.
- **Error Envelope:** `{"error": {"code": "<CODE>", "message": "<SAFE_MESSAGE>", "request_id": "<UUID>"}}`
- **Chat Stream Protocol:** `Content-Type: text/event-stream` with `x-vercel-ai-ui-message-stream: v1` and line-level flushing.
- **Provider-Independence Rule:** Supabase is used initially for Auth, PostgreSQL, and Storage, behind `TokenVerifier`, SQLAlchemy repositories + portable RLS (`app.current_user_id()`), and `StorageAdapter`.

---

## 4. Live Production Schema Verification (`Issue #1`) — Blocked on Production Access

27 historical SQL migrations exist in `supabase/migrations/`. Live production `pg_catalog` / `information_schema` export requires direct read-only access to the production Supabase project and must be reconciled before production cutover (Phase 10). All Phase 2 schema and Alembic work is verified against local PostgreSQL 17 + `pgvector`.
