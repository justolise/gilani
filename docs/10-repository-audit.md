# GilaniAI Repository Audit and Verification Register

**Repository:** `justolise/gilani`  
**Branch inspected:** `main`  
**Tree commit SHA observed:** `1f8304a902e82e9b81bb095f360a23c81bf9ae46`  
**Date:** 26 November 2026

## 1. Verified repository facts

- Root TypeScript application, not yet the target monorepo.
- TanStack Start/Router, React 19, TypeScript, Vite.
- Vercel AI SDK and multi-provider gateway.
- Supabase JS browser and server clients.
- Server-side `supabaseAdmin` uses service-role key and bypasses RLS.
- Auth request helper calls `supabaseAdmin.auth.getUser(token)` and then reads `user_roles`.
- Database queries use `.from()` and `.rpc()`.
- `src/server/chat/persistence.server.ts` persists user/assistant messages, audit logs and safety escalations.
- `src/server/chat/rag.server.ts` uses `match_note_chunks` and `match_global_note_chunks`.
- `src/server/rate-limit.server.ts` uses database RPC for rate counters and has module-scoped in-memory circuit-breaker state.
- Notes processing is client-orchestrated across create/chunk/finalize calls to fit the current serverless execution limit.
- M-Pesa initiation and callback handlers are present.
- Callback has a duplicate-completion guard but marks payment complete before separate plan/token credit operations.
- Capacitor Android project is present.
- `package-lock.json` exists; CI runs `npm ci`.
- CI uses Node 20 and currently runs typecheck and lint only.
- `.env.example` includes Supabase, AI, communications, M-Pesa, push and integration variable names.
- `supabase/config.toml` contains project ID.
- Supabase migration directory contains 27 tracked SQL migration files.
- No `docs/` directory is present in the inspected repository tree.
- `.gitignore` excludes `supabase/.temp/`; tree inspection showed `.temp` entries but ignored entries may be local/untracked artifacts. Verify repository tracking status before action.

## 2. Tables explicitly created by inspected migration history

`user_roles`, `profiles`, `conversations`, `messages`, `notes`, `note_chunks`, `quizzes`, `quiz_attempts`, `study_plans`, `analytics_events`, `escalations`, `audit_logs`, `contact_messages`, `rate_limits`, `payments`, `notifications`, `newsletter_subscribers`, `global_notes`, `global_note_chunks`.

Later migrations add columns and policies.

## 3. Known database portability blockers

1. Foreign keys to `auth.users`.
2. `on_auth_user_created` trigger and `handle_new_user()` function.
3. RLS uses `auth.uid()`.
4. Policies and grants refer to Supabase roles (`authenticated`, `anon`, `service_role`).
5. RAG depends on Supabase RPC.
6. Rate limiting depends on database RPC.
7. Server-side app uses Supabase service-role PostgREST client for all business data.
8. SQL functions and pgvector extension schema need portability validation.

## 4. Source-code references requiring inventory

The following are confirmed high-priority examples, not the complete inventory:

- `src/client/supabase.ts`
- `src/server/supabase.ts`
- `src/server/api-auth.server.ts`
- `src/server/chat/persistence.server.ts`
- `src/server/chat/rag.server.ts`
- `src/server/rate-limit.server.ts`
- `src/server/mpesa.server.ts`
- `src/fns/auth-actions.server-fns.ts`
- `src/fns/admin.server-fns.ts`
- `src/fns/tutor.server-fns.ts`
- `src/fns/notes.server-fns.ts`
- `src/fns/planner.server-fns.ts`
- `src/fns/quiz.server-fns.ts`
- `src/routes/api/chat.ts`
- `src/routes/api/mpesa/initiate.ts`
- `src/routes/api/mpesa/callback.ts`
- `src/routes/api/health.ts`

## 5. Verification register

| ID   | Item                                       | Why it matters                      | Required evidence                          |
| ---- | ------------------------------------------ | ----------------------------------- | ------------------------------------------ |
| V-01 | Live table/schema dump                     | Migrations may not match production | `pg_dump --schema-only` and catalog export |
| V-02 | RLS policies on every table                | Preserve exact security behavior    | `pg_policies` export                       |
| V-03 | Foreign keys to `auth.users`               | Identity decoupling                 | constraint catalog query                   |
| V-04 | All functions/triggers                     | Recreate portable behavior          | `pg_proc`, `pg_trigger` export             |
| V-05 | pgvector version/schema/indexes            | RAG portability                     | extension and index catalog                |
| V-06 | `increment_topup_tokens` function          | Code calls this RPC                 | live function definition and tests         |
| V-07 | `message_feedback` and `notification_logs` | Source references; migration gap    | live table definitions and grants          |
| V-08 | Other referenced tables                    | Prevent missing schema in baseline  | source scan + catalog comparison           |
| V-09 | Cron jobs/webhooks/realtime                | Hidden operational dependencies     | Supabase dashboard/CLI export              |
| V-10 | JWT signing algorithm and JWKS             | Correct FastAPI verification        | Auth project settings                      |
| V-11 | Current plan tiers/prices/limits           | Billing and rate-limit behavior     | `shared/plans.ts` + admin settings         |
| V-12 | M-Pesa callback retry behavior             | Financial correctness               | sandbox/production evidence                |
| V-13 | Storage buckets/policies                   | Upload parity                       | bucket/policy export                       |
| V-14 | Canonical domains                          | OAuth/CORS/redirects                | DNS, Vercel and Supabase Auth settings     |
| V-15 | Hosting regions and connection pooling     | Latency and connection safety       | provider dashboards                        |
| V-16 | Email delivery and consent settings        | Auth and transactional email        | provider config and templates              |
| V-17 | Licensed curriculum content                | Public/RAG use                      | source rights register                     |
| V-18 | Data retention and minor consent           | Legal/privacy compliance            | product policy and legal review            |

## 6. Current code issues to address during migration

- Role assignment/onboarding must never overwrite existing role as a side effect of login or verification. Current `assignUserRole` deletes an existing role before inserting the requested one; the authorization and transition rules require a dedicated redesign.
- Health endpoint currently checks database through Supabase PostgREST; target should distinguish process liveness from database readiness.
- Rate-limit circuit breaker is module-scoped in memory and not shared across serverless instances.
- Payment completion and benefit application are separate operations; make them atomic.
- Notes processing is client-orchestrated; move durable work to a server-side job queue after confirming execution constraints and UX behavior.
- Admin handlers sometimes return empty collections/default stats when authorization fails; standardize explicit 401/403 behavior.
- The initial role and profile schema references Supabase Auth directly.
- The API migration PDF proposes FastAPI, but current business logic is still in TypeScript server functions and route handlers.

## 7. Domain and product verification

- Current code defaults some application URLs to `https://gilaniai.site`.
- Repository metadata homepage is `https://gilaniai.vercel.app`.
- PDF architecture diagrams use `.com` subdomains.
- Confirm canonical site, app and API domains before configuring CORS, OAuth callbacks, email links, mobile deep links and redirects.

## 8. Important caution

A source-code scan and tracked migration review cannot establish the complete live production schema. The final baseline must be generated from the actual Supabase database and compared with the 27 tracked migrations. Do not create an Alembic baseline or move production data until this reconciliation is complete.
