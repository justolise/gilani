# GilaniAI Business Logic Specification

This document defines the rules that must be enforced in API services and database constraints. UI validation is helpful but is never the security boundary.

## 1. Identity and onboarding

### Principal

A verified Supabase JWT supplies the immutable external identity UUID (`sub`). The application resolves that UUID to `app_users.id`.

### First-time provisioning

- Verify JWT before creating any application record.
- Insert `app_users` idempotently.
- Create a profile if absent.
- Assign `student` only when no role exists and the account is eligible for onboarding.
- Never overwrite an existing role during login, token refresh, email verification or profile synchronization.
- Sync only explicitly permitted identity fields (email, display name, verified state) from trusted Auth data.
- Role changes require a separate administrative service.

### Account deletion

- Verify the user's current session and OTP confirmation according to the existing flow.
- Mark deletion request and perform a defined deletion/anonymization workflow.
- Revoke/delete Supabase Auth identity only at the correct point in the workflow.
- Delete or anonymize application records according to retention/legal policy.
- Preserve legally required financial/audit records with personal data minimized or pseudonymized where legally permitted.
- Remove associated storage objects and embeddings.
- Make deletion idempotent and auditable.

## 2. Roles and permissions

Roles: `student`, `teacher`, `admin`.

- Student: read/write own profile, conversations, messages, notes, chunks, quizzes, attempts, plans, preferences and permitted personal records.
- Teacher: student support and escalation access only under explicit assignment or approved organization/school scope. The existing database has broad teacher read policies for some data; these must be reviewed and narrowed before porting.
- Admin: platform administration, role management, operational settings and platform-wide review.
- No client-side role claims are authoritative.
- Role changes use an allowlisted role enum and explicit transition rules.
- Admin cannot accidentally remove their own final admin access.
- Every role transition records actor, subject, previous role, new role, timestamp and reason.
- Elevated role grants require an authorized admin and optional second-person approval if product risk warrants it.

## 3. Conversation and message rules

- A conversation belongs to exactly one owner (`user_id`).
- All thread operations verify ownership or explicit privileged access.
- A message belongs to a conversation and owner; database constraints or service checks must prevent mismatched owners.
- Message roles are allowlisted (`user`, `assistant`, `system`, and tool representation only if the schema supports it).
- User content is size-limited and sanitized for storage/rendering as appropriate.
- Do not treat sanitization as a prompt-injection defense.
- Retry removes/replaces only the prior assistant result associated with the intended turn; it must not delete unrelated conversation history.
- Concurrent requests for one conversation need an ordering/locking strategy or deterministic turn identifiers.
- On client disconnect, persist available partial output with an explicit incomplete state or record a failed generation; do not silently lose the interaction.
- Delete thread cascades to messages according to the agreed retention policy.

## 4. AI generation and model routing

- Model IDs are allowlisted server-side.
- User cannot select arbitrary provider endpoints or credentials.
- Provider wrapper enforces timeout, retry/backoff, output limits and token budget.
- Fallback model is used only for eligible transient/provider failures.
- Do not retry non-idempotent side effects blindly.
- Store provider, model, prompt version, token usage, latency and cost metadata.
- Never log raw secrets, access tokens or unnecessary student prompts.
- Prompt version changes require AI evaluation before merge.

## 5. RAG and notes

### Personal notes

- A note is owned by one application user.
- Chunks inherit note ownership and are only retrievable by that owner.
- Note states: `processing`, `ready`, `failed`.
- A note becomes `ready` only after required extraction/chunk/summary steps have completed according to the chosen partial-failure policy.
- Retry clears or replaces prior chunks deterministically to avoid duplicate embeddings.
- Deleting a note deletes its chunks and storage object, with retryable cleanup.

### Global notes

- Admins can create/update/delete global resources.
- Students can read approved resources.
- Only approved, licensed content may enter the global corpus.
- Global chunks inherit source metadata and are not mixed with private learner content.
- Retrieval filters curriculum, subject and level before vector ranking where metadata exists.
- Personal and global retrieval failures should be independently observable.

### Embedding compatibility

- Initial vector dimension: 768 (verified in current migrations and embedding calls).
- A future model/dimension change requires a new column/table or a controlled re-embedding migration; never silently mix dimensions.

## 6. Quiz generation and attempts

- Enforce plan limits before invoking an AI provider.
- Validate generation output against the schema.
- Persist quiz and attempt with user ownership.
- Correct answer index must be 0–3.
- Exactly four options are required under the current schema.
- Score calculation is server-side.
- Weak topics are derived from validated submitted answers, not trusted from the client.
- Quiz generation caches are scoped by user, topic, difficulty and count.
- A cache hit must not bypass authorization or usage policy unless explicitly defined.

## 7. Study planning

- Enforce plan quota before generation.
- Exam date, if provided, must be in the future.
- Generated tasks must validate against date, subject, topic, duration and priority schema.
- Total daily duration should respect the user's declared time budget and product prompt rules.
- Weak quiz topics may influence prioritization.
- Persist plan items with stable IDs and completion state.
- Updates must be scoped to the owner.

## 8. Escalations

- A student can create an escalation only for a conversation they own.
- Only one open escalation per conversation (enforce with a partial unique index where possible, not just a pre-insert read).
- Reviewer must be a teacher/admin and within permitted school/assignment scope.
- Status transitions are explicit: open -> in_review -> resolved (confirm actual enum/status values in production).
- Students may view their own escalation status; teacher/admin access is scoped.
- Notifications are emitted after the transaction commits.
- Safety-generated escalations should not expose internal safety scores or sensitive system details to students.

## 9. Plans, quotas and rate limits

- Plan and expiry are read from authoritative application records.
- Expired paid plan falls back to free plan according to product rules.
- Per-action limits are configurable by plan.
- Rate limit counters are atomic and distributed (Redis).
- Redis key includes stable user ID, action and window.
- Use UTC internally; current product daily reset behavior is East Africa Time (UTC+3) and must be preserved explicitly.
- Return HTTP 429 and `Retry-After`.
- Do not decrement a counter for arbitrary client errors; refund quota only for defined pre-generation failures and make refund atomic/idempotent.
- Admin changes to limits are audited and invalidate relevant cache.

## 10. M-Pesa payment rules

### Initiation

- Authenticate user.
- Validate Kenyan phone number.
- Validate plan or top-up amount using server-owned pricing.
- Create a payment intent with unique internal ID and idempotency key before or atomically around STK initiation.
- Store Safaricom checkout identifiers.
- Do not trust amount or plan price supplied by browser.
- Reconcile if STK was sent but local persistence failed.

### Callback

- Validate callback secret/signature using constant-time comparison where applicable.
- Validate payload shape.
- Find payment by unique checkout request ID.
- Verify transaction status with Safaricom in production.
- Process each payment exactly once.
- Within one database transaction: lock payment row, confirm pending state, mark successful, activate plan or add wallet tokens, append ledger entry, write outbox event.
- Duplicate callbacks return successful acknowledgement without duplicate credits.
- Failed callbacks update status but never credit.
- Email/SMS is sent from an outbox worker after commit.

### Financial invariants

- Payment amount/currency/plan are immutable after initiation except through audited correction.
- Completed payment cannot be changed back to pending.
- Token balance changes must have a corresponding ledger record.
- A top-up credit is unique per payment.
- A plan activation references the payment that caused it.
- Financial history is append-only or correction-based; do not delete completed financial records.

## 11. Notifications

- Notification creation is a business event, not a side effect that can cause the main transaction to fail.
- Persist notification/outbox record transactionally.
- Deliver asynchronously with retries and idempotency.
- Respect user preferences for optional channels.
- Record delivery attempt, provider ID, status and error category.
- Avoid logging message content unless necessary.

## 12. Audit rules

Audit at minimum:

- Role changes.
- Admin setting/rate-limit changes.
- Payment state and credit events.
- Account deletion requests/completions.
- Escalation assignment/resolution.
- Privileged data export or access if required by policy.

Audit records should be append-only for normal application roles and include actor, action, subject, timestamp, request ID and safe metadata.
