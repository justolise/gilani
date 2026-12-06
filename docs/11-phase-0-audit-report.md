# GilaniAI — Phase 0 Discovery and Audit Report

**Status:** Complete  
**Audit type:** Read-only inspection  
**Project:** `justolise/gilani`  
**Inspected working branch:** `migration/monorepo-foundation`  
**Audit date:** 2026-11-28

> This report records findings from the Phase 0 inspection. It is a reference for architecture and migration planning, not an implementation specification. Findings describe the inspected legacy system and must be revalidated before changing production systems.

## 1. Executive summary

GilaniAI is an existing AI-powered learning platform with substantial implemented functionality: AI tutoring, curriculum retrieval, personal notes, quizzes, study planning, teacher escalations, administration, M-Pesa payments, notifications and scheduled operations.

The legacy application is tightly coupled to Supabase Auth, Supabase database APIs, Supabase RPC functions, RLS policies and Supabase Storage infrastructure. The agreed direction is a fully independent platform, including database, authentication and storage. The legacy implementation is a functional reference, not a codebase to reproduce unchanged.

The audit identified priority concerns in database authorization, payment fulfilment, AI persistence and safety, server-side validation, deployment configuration and operational recovery.

No production changes were made during this audit. Existing uncommitted work was intentionally preserved.

## 2. Target architecture direction

| Layer                 | Target                                                   |
| --------------------- | -------------------------------------------------------- |
| Public website        | Astro                                                    |
| Study application     | React, Vite, TypeScript                                  |
| Backend API           | FastAPI, Python                                          |
| Primary database      | Standard PostgreSQL                                      |
| Vector search         | pgvector behind a retrieval abstraction                  |
| Database access       | SQLAlchemy and Alembic                                   |
| Background processing | Redis and Arq                                            |
| AI integration        | Provider-independent AI gateway                          |
| File storage          | S3-compatible storage through a provider-neutral adapter |
| Authentication        | Independent identity and authorization; no Supabase Auth |
| Local infrastructure  | PostgreSQL/pgvector, Redis and MinIO                     |
| Deployment            | Independently deployable applications and services       |

Prefer a properly managed, self-hostable OIDC identity provider over custom password/session security. Preserve existing user UUIDs where feasible. Password-hash portability from Supabase Auth is unresolved; plan for reauthentication or a forced password reset if hashes cannot be safely transferred.

## 3. Existing product capabilities observed

| Area            | Existing capability                                                           |
| --------------- | ----------------------------------------------------------------------------- |
| Authentication  | Supabase Auth, profiles and application roles                                 |
| AI tutoring     | Multi-provider gateway, streaming chat and conversation persistence           |
| RAG             | Personal notes and shared curriculum retrieval using embeddings               |
| Notes           | Chunking, embedding, summarisation and personal document workflows            |
| Quizzes         | AI-generated multiple-choice quizzes, attempts and weak-topic tracking        |
| Study planning  | AI-generated study schedules informed by quiz performance                     |
| Teacher support | Student escalations, reviewer assignment and resolution                       |
| Administration  | User management, platform statistics and global curriculum notes              |
| Payments        | M-Pesa STK Push, callbacks, subscriptions and token top-ups                   |
| Notifications   | In-app, email and web push                                                    |
| Operations      | Vercel deployment, scheduled jobs, GitHub Actions and monitoring integrations |

## 4. Database, authentication and security findings

### 4.1 Supabase coupling

The application relies on:

- Supabase Auth as the identity provider.
- Foreign keys from application tables to `auth.users`.
- Auth lifecycle triggers that create and synchronize profiles.
- Supabase RPC functions for RAG, rate limits and token top-ups.
- Supabase administrative access from server functions.
- Supabase RLS policies and database grants.

The live database inspection found 21 public application tables. Two live tables, `message_feedback` and `notification_logs`, were not present in the tracked migration history inspected at the time. Migration-history parity therefore must not be mistaken for live-schema parity.

### 4.2 High-priority database authorization findings

The inspected live database definitions and grants revealed:

1. `increment_topup_tokens` was a publicly executable `SECURITY DEFINER` function accepting a supplied user ID and token amount. This presents a serious authorization risk if reachable by untrusted callers.
2. Some `match_note_chunks` overloads accepted a caller-supplied user ID and ran with elevated privileges, potentially allowing access to another user's personal note chunks.
3. Rate-limit functions accepted arbitrary keys and had broad execution permissions, creating potential rate-limit bypass or information-disclosure risks.
4. Some RLS policies were overly permissive or duplicated, including broad newsletter and notification policies.
5. RLS policies do not independently grant table privileges; both policy and table-level grants determine access.

These findings are based on the inspected definitions and grants. Their exact exploitability depends on execution paths, effective privileges and runtime exposure and should be verified before remediation.

### 4.3 Identity migration

Many application records reference `auth.users`. The independent system needs a platform-owned identity model and explicit authorization boundaries.

Preserve user UUIDs where possible to maintain historical relationships. Do not assume Supabase password hashes can be transferred. Design a controlled reauthentication or password-reset process if necessary.

### 4.4 Storage

The inspected Supabase Storage instance had zero buckets and zero objects. No existing user files were found to migrate from Storage at the time of inspection. The target should use an S3-compatible abstraction, with MinIO for local development.

### 4.5 Exposed temporary database credential

A temporary database credential was displayed during an earlier diagnostic dry-run and must be treated as compromised. It is intentionally not reproduced in this report. Invalidate or rotate it after checking dependencies. Do not reuse or share it.

No production credential rotation or database security change was performed as part of Phase 0.

## 5. AI tutoring and RAG findings

### 5.1 Existing capabilities

- The AI gateway supports multiple providers, including Gemini, Groq, DeepSeek, OpenAI and Mistral.
- RAG searches personal notes and shared curriculum chunks.
- Embeddings are 768-dimensional in the inspected implementation.
- The notes pipeline chunks source material, generates embeddings, summarises chunks and finalises a combined summary.
- Chat history is used to construct the model prompt.

### 5.2 Gaps and risks

- RAG embedding generation is gated on the presence of `GEMINI_API_KEY`, so alternative embedding providers cannot necessarily help when Gemini is not configured.
- Provider fallback may substitute a provider default model instead of preserving the requested model.
- A prompt-injection check fails open when its checking service is unavailable. This is an availability-versus-safety decision that needs an explicit policy.
- User-message and assistant-message persistence failures can be logged without preventing a response from being delivered. A student may receive an answer that was not saved.
- Audit records hardcode Google as the provider even when fallback providers may be used.
- Safety escalation depends on provider-specific safety metadata and may not behave consistently across providers.
- Some chat error handling can return HTTP 200 with an error in the stream, making failed requests appear successful to monitoring.
- Prompt construction accepts system/tool roles in its schema but treats every non-assistant role as a user role.
- Code execution through Judge0 requires strict sandboxing, resource limits and time limits in the replacement.

### 5.3 Target requirements

- Provider-independent generation and embedding interfaces.
- Explicit model selection and auditable fallback decisions.
- Durable conversation persistence and clear handling of interrupted streams.
- Provider-neutral safety classification and escalation.
- Retrieval ownership checks enforced by the backend.
- Background document ingestion and summarisation using Redis/Arq.
- Strictly sandboxed code execution.

## 6. Quiz findings

### 6.1 Existing safeguards

- Quiz generation requires authentication and checks plan-based rate limits.
- Zod validates request and generated-question structures.
- Personal notes and shared curriculum content can ground generation.
- Quiz submission checks that the quiz belongs to the authenticated student.
- Correctness is computed server-side from the stored answer key.
- Quiz deletion checks ownership.

### 6.2 Gaps and risks

- Submitted answers are not checked against the complete question set. A caller may omit questions or submit duplicate question IDs.
- A client-supplied topic can influence weak-topic analytics instead of always using the stored question topic.
- Quiz and attempt deletion are separate operations, and the inspected function does not check both delete errors.
- The five-minute deduplication cache is in application memory, is not shared across instances and has no general expiry cleanup.

### 6.3 Target requirements

Validate completeness and uniqueness of submitted answers, derive analytics only from server-owned question data, use transactions for related deletes, and use shared cache infrastructure where caching is required.

## 7. Study planner findings

### 7.1 Existing safeguards

- Plan generation requires authentication and checks plan-based limits.
- Recent weak topics are queried using the authenticated student's ID.
- Plan updates and deletions include ownership checks.
- Generated plan items have a structured schema and maximum count.

### 7.2 Gaps and risks

- Generated item dates are not independently checked against the requested plan period.
- Daily total study time is specified in the prompt but not independently validated by the server.
- Toggling completion uses a read-modify-write sequence; concurrent updates may overwrite each other.
- The five-minute planner cache is in-memory and unsuitable as shared cache across multiple application instances.
- “Today” is derived from the server's UTC date; the replacement should define and consistently use the student's timezone.

### 7.3 Target requirements

Validate generated dates and per-day duration totals, use safe transactional or atomic updates, use shared cache infrastructure, and model timezone explicitly.

## 8. Teacher escalation findings

### Existing safeguards

- Teacher functions require teacher or administrator authorization.
- Teachers list escalations assigned to them.
- A teacher cannot resolve or edit a draft for an escalation assigned to another reviewer.
- Administrators have a broader access path.
- Escalations use in-app and transactional email notifications.

### Gaps and target requirements

- Duplicate prevention checks for an existing open escalation and inserts in separate operations. Concurrent requests can race unless a database constraint or transaction prevents duplicates.
- Reviewer assignment and administrator access must be enforced in backend services, not only in browser route guards or UI state.
- The replacement should preserve distinct student, assigned-teacher and administrator permissions.

## 9. M-Pesa payment findings

**Priority: critical**

### 9.1 Existing flow and issues

1. STK Push is initiated before a durable payment record is inserted. If insertion fails, the customer may receive a prompt without a corresponding application record.
2. Payment initiation can return success even when the payment record insert fails.
3. The callback marks a payment completed and then separately grants the associated benefit. If benefit delivery fails, a later callback may be ignored because the payment is already completed.
4. Provider verification checks a success result code but does not fully compare the provider transaction against the expected amount, payer and payment intent.
5. The callback secret is included in the callback URL query string, where it may appear in logs.
6. Forwarded IP headers are only trustworthy when the application is behind a correctly configured trusted proxy.
7. The daily stuck-payment cron only logs pending payments older than 30 minutes. It does not query Safaricom, reconcile missed callbacks, retry fulfilment or send a real alert.
8. The payment schema references `auth.users` and stores the amount as `REAL`.

### 9.2 Target payment lifecycle

Design a recoverable and auditable payment state machine:

1. Create a durable payment intent before initiating the provider request.
2. Initiate STK Push and persist the provider checkout reference.
3. Authenticate the callback using a provider-appropriate mechanism.
4. Verify the transaction against the stored intent, including amount, currency, payer and provider reference.
5. Fulfil the benefit exactly once using idempotent processing.
6. Reconcile missed callbacks and recover failed fulfilment.
7. Audit all state transitions and expose operational alerts.

Use a provider-independent payment interface. Store money using integer minor units or an exact decimal representation, with currency explicit.

## 10. Deployment and operations findings

### 10.1 Existing deployment

- Vercel is the inspected deployment platform.
- No Dockerfile or Docker Compose file was found in the inspected repository paths.
- GitHub Actions has a CI workflow that runs TypeScript typechecking and ESLint.
- The inspected CI workflow does not run the test suite or production build.
- Root environment documentation contains variables for Supabase, AI providers, M-Pesa, email, push notifications and monitoring.
- The new API environment example includes PostgreSQL and Redis settings.

### 10.2 Scheduled jobs

The inspected `vercel.json` configures:

| Job                         | Schedule         | Finding                                                 |
| --------------------------- | ---------------- | ------------------------------------------------------- |
| Notifications digest        | Monday 05:00 UTC | Weekly digest endpoint                                  |
| Stuck M-Pesa payments check | Daily 06:00 UTC  | Monitoring only; does not reconcile or recover payments |

The live database did not have `pg_cron` installed and no `cron.job` table was present. The Vercel cron configuration is the confirmed scheduler in the inspected setup.

### 10.3 Security configuration concern

`vercel.json` sets:

`DANGEROUSLY_DEPLOY_VULNERABLE_TANSTACK_START_XSS=1`

The setting name warrants investigation. Determine why it is required and whether the underlying issue can be resolved before production deployment. Do not carry it into the replacement architecture without explicit security review.

### 10.4 Target operational requirements

- Add tests, migration validation and production build checks to CI.
- Containerise independently deployable services.
- Add health and readiness checks with distinct semantics.
- Implement backups and routinely tested restoration.
- Add structured logging, metrics, tracing and actionable alerts.
- Implement real payment reconciliation and recovery.
- Document incident response, deployment rollback and disaster recovery.

## 11. Additional product and compliance considerations

Carry these requirements into architecture and beta planning:

- Curriculum content licensing and permitted use.
- Student privacy and data retention.
- Age-appropriate safety controls and protections for minors.
- Auditability of administrative and payment actions.
- AI evaluation, safety regression testing and model/provider observability.
- Data export, deletion and account lifecycle requirements.

## 12. Prioritised migration workstreams

| Priority | Workstream                  | Required outcome                                                   |
| -------- | --------------------------- | ------------------------------------------------------------------ |
| P0       | Identity and authorization  | Independent authentication, roles and ownership checks             |
| P0       | Database independence       | PostgreSQL schema, migrations and removal of Supabase dependencies |
| P0       | Payment integrity           | Recoverable, idempotent payment processing                         |
| P0       | Data migration              | Preserve users, conversations, notes, quizzes and payment history  |
| P1       | AI gateway                  | Provider-independent generation, embeddings and safety             |
| P1       | RAG                         | Secure personal and shared curriculum retrieval                    |
| P1       | Core learning features      | Chat, notes, quizzes and study planning                            |
| P1       | Teacher and admin workflows | Secure assignment, moderation and administration                   |
| P1       | Background processing       | Redis and Arq                                                      |
| P1       | Storage                     | Independent S3-compatible storage                                  |
| P2       | Notifications               | Independent email, in-app and push services                        |
| P2       | Observability               | Structured logs, metrics, tracing and alerts                       |
| P2       | Production operations       | Backups, recovery, deployment and incident runbooks                |
| P2       | Beta readiness              | Security, privacy, AI evaluation and load testing                  |

## 13. Phase 0 completion record

Phase 0 inspection is complete:

- Existing product and application structure reviewed.
- Database tables, migrations, functions, policies and grants inspected.
- Authentication, AI tutoring and RAG inspected.
- Quiz, study-planning and teacher workflows inspected.
- M-Pesa payment processing and scheduled checks inspected.
- Deployment configuration, CI and operational documentation inspected.
- Risks and migration requirements recorded.

**Phase 0 status: CLOSED.**

No implementation changes were made during the audit. Existing uncommitted work was preserved.

## 14. Next phase

Proceed to **Phase 1 — Architecture and Migration Design**:

1. Final monorepo structure and application boundaries.
2. Independent identity and authorization design.
3. PostgreSQL schema and migration strategy.
4. API contracts and backend module boundaries.
5. AI gateway, RAG and background-job architecture.
6. Data migration and payment reconciliation strategy.
7. Local development infrastructure and deployment design.
8. Security, testing and beta acceptance criteria.

The central migration principle is to preserve valuable product workflows while redesigning the underlying architecture. The legacy implementation is a reference, not a requirement to reproduce its existing dependencies or weaknesses.
