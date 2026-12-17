# GilaniAI Product Requirements Document (PRD)

**Version:** 1.0 draft  
**Product:** GilaniAI  
**Primary market:** Learners in Kenya from basic education through TVET, colleges and universities  
**Curriculum coverage:** CBC, CBE, KCSE, IGCSE, TVET, colleges and universities (subject to verified content coverage, qualification metadata and licensing)

## 1. Product vision

GilaniAI is an AI tutoring and study-support platform. Learners use a conversational tutor to understand school concepts, work through mathematics and science, study from their own documents, practise with quizzes, and plan revision. Teachers and administrators have elevated tools for reviewing escalations, supporting learners and operating the platform.

The product should be reliable on mobile devices and constrained networks, preserve learner work, provide age-appropriate educational assistance, and support a sustainable subscription/payment model.

## 2. Product goals

1. Give learners accessible, curriculum-aware explanations.
2. Preserve tutoring conversations and learning resources across sessions and devices.
3. Improve answers with retrieval from learner notes and approved curriculum resources.
4. Support independent practice through quizzes and study plans.
5. Enable teacher review when a learner requests help or safety handling requires escalation.
6. Provide transparent usage limits, plans and payment status.
7. Give administrators tools to manage roles, plans, limits, feedback and platform operations.
8. Make the platform deployable independently across web, API and database providers.
9. Protect personal information, particularly because many users are minors.

## 3. Users and roles

### Student

- Registers and signs in through Supabase Auth.
- Completes onboarding and receives the default `student` application role.
- Uses the tutor, threads, notes, quizzes and study planner.
- Views and manages own content and settings.
- Requests teacher review of a conversation.
- Views own usage, plan and payment history.
- Cannot grant themselves teacher or admin privileges.

### Teacher

- Uses teacher-facing escalation/review functionality.
- Can access only the learner data required for an authorized teaching purpose.
- Can review assigned or permitted escalations and respond.
- Cannot manage platform-wide roles, payments or system settings unless separately granted admin authority.

### Admin

- Manages application roles through explicit administrative actions.
- Reviews platform users, feedback, contact messages, escalations, plans/payments and rate-limit configuration.
- Performs privileged operations with audit records.
- Cannot erase financial history to conceal a transaction.

**Role names verified in the initial schema:** `student`, `teacher`, `admin`. The role is stored in `user_roles`, not trusted from client input or user-editable metadata.

## 4. Core capabilities and requirements

### 4.1 Authentication and onboarding

- Email/password sign-up with email verification.
- Google OAuth.
- Sign-in, sign-out, session refresh and forgot-password.
- OTP-confirmed account deletion flow.
- First-time profile creation and default student role assignment.
- Profile completion and curriculum preference.
- API requests use a Supabase-issued bearer token.
- API verifies token validity and loads authoritative application role from PostgreSQL.

Acceptance:

- A valid Supabase token identifies exactly one application user.
- A missing, invalid, expired or revoked token cannot access protected operations.
- First profile provisioning is idempotent.
- Login and email verification never downgrade an existing role.
- Client-provided role values cannot grant privileges.

### 4.2 AI tutoring and conversations

- Authenticated learner sends a message to a conversation.
- API validates ownership and payload size.
- API applies plan-aware rate limits.
- Safety checks run before model generation.
- Curriculum/learner context is retrieved where available.
- Model provider wrapper selects an allowed model and handles timeouts/retries/fallback.
- Response streams using the Vercel AI SDK UI message stream protocol.
- User and assistant messages, relevant annotations, usage and audit events are persisted.
- Learner can list, open, rename, retry and delete own conversations as supported by current product behavior.

Acceptance:

- A learner cannot read, modify, retry or delete another learner's conversation.
- Streaming remains line-oriented with the documented 20 ms smoothing behavior in the client where applicable.
- Partial output is persisted or explicitly marked incomplete on disconnect.
- The frontend receives structured error events rather than a silent stream termination.
- Existing message parts, reasoning/tool metadata and provider thought signatures are preserved where supported.

### 4.3 Notes and document learning

- Learner submits supported document/text content.
- System validates file type, size and ownership.
- Text is extracted and chunked.
- Embeddings and summaries are generated.
- Personal chunks are associated with the owning learner.
- Notes progress through `processing`, `ready` or `failed`.
- Learner can retry or delete a failed/owned note.
- Retrieved note content is treated as untrusted context, not instructions.

### 4.4 Curriculum knowledge and RAG

- Supported education contexts include CBC, CBE, KCSE, IGCSE, TVET, colleges and universities; A-Level, IB and legacy 8-4-4 may remain available where resources exist.
- CBC and CBE are distinct concepts: CBC identifies the Kenyan basic-education curriculum context; CBE describes a competency-based learning/assessment approach and requires a specific qualification or awarding body for compliance claims.
- Learner and resource metadata should identify jurisdiction, curriculum/framework, awarding or examination body, qualification/programme, level, subject/trade, topic, learning outcome, assessment type, academic year and syllabus edition where applicable.
- Approved global curriculum resources are available to learners as read-only retrieval material.
- Admins manage global resources and record source attribution, source URL, edition, licence and redistribution permissions.
- Personal notes remain private to their owner and are labelled as learner-provided evidence, never as official curriculum authority.
- Retrieval filters personal content by user ID and global content by curriculum, subject and learner level before vector ranking.
- Every retrieved chunk carries parent-resource and chunk identifiers; answers expose source annotations and persist citation metadata with the message.
- Citation IDs must resolve to retrieved source records. The tutor must not invent URLs, titles, page numbers, editions or references.
- Initial embedding dimension remains 768 until a separately tested embedding migration is approved.

### 4.5 Quizzes

- Learner generates a quiz within plan limits.
- Quiz contains 3–15 multiple-choice questions under the current generation schema.
- Each question has four options, one correct answer, explanation, difficulty and topic.
- Learner submits answers and receives a score and weak-topic feedback.
- Quiz attempts are retained as learning history.
- Planner may use recent weak topics to personalize study tasks.

### 4.6 Study planner

- Learner generates a study plan from exam goal, subjects, time budget and optional exam date.
- Plan tasks are actionable and dated.
- Generated items are persisted to the learner's account.
- Learner can view and update completion state.
- Generation is constrained by plan limits and validates that an exam date is in the future.

### 4.7 Teacher escalation

- Learner requests review of a conversation or the system creates a safety-related escalation.
- Duplicate open escalations for one conversation are prevented.
- Optional reviewer assignment is validated against teacher/admin role.
- Teacher/admin can review and resolve permitted escalations.
- Notifications are sent without exposing private content to unauthorized recipients.

### 4.8 Plans, billing and M-Pesa

- User selects a paid plan or token top-up.
- API validates plan, amount and Kenyan phone number.
- API initiates Safaricom STK Push and persists a pending payment.
- Callback is authenticated and payload validated.
- Production callback status is verified with Safaricom before crediting.
- A payment is applied at most once.
- Plan activation or token credit is atomic with payment completion.
- Email/SMS receipts are retried independently and do not reverse a completed payment.

### 4.9 Notifications and communications

- In-app notifications.
- Email and SMS notifications.
- Web push notifications.
- User preferences govern non-essential notifications.
- Critical security/payment events follow explicit delivery rules.
- Delivery failures are recorded and retried where appropriate.

### 4.10 Administration

- User and role management.
- Escalation review.
- Feedback and contact-message review.
- Plan and subscription/payment visibility.
- Rate-limit configuration.
- Platform usage/health metrics.
- Administrative actions are audited.

## 5. Non-functional requirements

- Security: deny by default, server-side authorization, RLS defense-in-depth.
- Privacy: minimize collection, retention and access to learner data.
- Reliability: idempotent payment callbacks and background jobs.
- Performance: chat time-to-first-token target under 1.5 s p50 as a target, not a guarantee.
- Frontend: initial JavaScript target under 250 KB gzipped, with heavy renderers lazy-loaded.
- Public site: Lighthouse mobile performance target 95+.
- Mobile/slow networks: graceful loading, retry, stream recovery and usable mobile layouts.
- Observability: request IDs, structured logs, traces, latency, error rate and AI cost.
- Portability: application database operations use standard PostgreSQL through SQLAlchemy; no feature-level dependency on Supabase PostgREST.

## 6. Out of scope for Option A

- Replacing Supabase Auth.
- Moving object storage away from Supabase Storage in the first release.
- Rewriting the AI product or redesigning all user-facing workflows.
- Changing the curriculum scope without a product/content decision.
- Migrating production data to a new database host during the initial portability implementation.
- Removing Capacitor Android support.

## 7. Success measures

- All production application-data operations go through the API/database abstraction.
- No application repository depends on Supabase `.from()` or `.rpc()` for business data after cutover.
- Local independent PostgreSQL passes migration, RLS, API and RAG integration tests.
- Existing accounts and UUIDs remain valid.
- No payment is duplicated or lost in callback retry tests.
- Chat, notes, quiz, planner and teacher workflows pass parity tests.
- Staging soak test and rollback rehearsal pass before production cutover.
