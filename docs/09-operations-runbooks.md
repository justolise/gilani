# GilaniAI Operations Runbooks

## 1. Database outage

1. Check API readiness, DB host status and connection pool metrics.
2. Confirm network, DNS, TLS and credential validity.
3. Check provider incident status and maintenance window.
4. Stop retry storms; use bounded exponential backoff.
5. Preserve payment callback acknowledgements only if the callback has been durably recorded; otherwise return the provider-appropriate retryable response.
6. Do not disable authorization/RLS to restore service.
7. Restore from backup/PITR only after incident lead approval.
8. Verify schema, row counts and critical records.
9. Run smoke tests before restoring traffic.
10. Record incident timeline and corrective actions.

## 2. Database backup and restore

- Enable provider-supported point-in-time recovery where available.
- Take scheduled logical backups for portability.
- Encrypt backups at rest and in transit.
- Store backup credentials separately.
- Test restore at least quarterly and before provider migration.
- Restore into an isolated environment.
- Verify extensions, roles, grants, RLS, functions, triggers, data and sequences.
- Record recovery point and recovery time achieved.

## 3. Future PostgreSQL provider migration

Preconditions:

- Application passes independent PostgreSQL integration tests.
- Target host supports required PostgreSQL version and pgvector.
- Target roles, TLS, connection pool and backup policy are configured.
- Restore drill has passed.
- Cutover and rollback owners are assigned.

Procedure:

1. Freeze schema changes.
2. Take verified source backup.
3. Restore or replicate to target.
4. Recreate roles/grants/extensions/policies/functions/jobs.
5. Compare schema and row counts.
6. Run integrity checks and representative query comparisons.
7. Run API/RLS/RAG tests against target.
8. Freeze writes or use replication catch-up.
9. Switch runtime `DATABASE_URL`.
10. Restart API/workers and run smoke tests.
11. Monitor error rates, pool saturation, latency, RAG and payments.
12. Keep source database intact until rollback window expires.

Rollback:

- If no target writes occurred, point back to source.
- If target accepted writes, do not simply repoint; reconcile or reverse-replicate those writes first.
- Never destroy source data during the rollback window.

## 4. M-Pesa reconciliation

1. Find the payment by payment ID or the user's idempotency key; use the checkout request ID when one was returned.
2. If a checkout request ID exists, query Safaricom transaction status for production.
3. If the payment is `initiation_unknown` and has no checkout ID, inspect Daraja/provider records and application logs; do not create a new STK request until the original attempt is resolved.
4. Compare amount, persisted payer phone, plan/top-up type and receipt.
5. Inspect payment state, the unique fulfilment marker, plan activation and wallet ledger.
6. If provider confirms payment but the app did not credit, run an idempotent reconciliation operation.
7. If the app credited but provider status is uncertain, freeze duplicate processing and escalate.
8. Record actor, evidence and correction in the audit log.
9. Send a receipt only after financial state is confirmed.

## 5. AI provider outage

1. Inspect provider error rate, latency and quota.
2. Enable configured fallback model if eligible.
3. Preserve allowed model and safety policy.
4. Avoid unbounded retries.
5. Queue non-urgent jobs where appropriate.
6. Inform users with a stable retry message.
7. Track additional cost and fallback usage.

## 6. Redis outage

1. Check Redis health, connection limits and provider status.
2. Decide rate-limit failure mode explicitly; do not silently allow unlimited AI spending.
3. If using a temporary DB fallback, cap concurrency and document it.
4. Ensure queue jobs are not acknowledged before durable completion.
5. Recover and reconcile stale jobs/counters as required.

## 7. Auth or email delivery outage

1. Separate Supabase Auth availability from application DB health.
2. Verify project URL, JWT signing keys/JWKS and email provider.
3. Do not weaken JWT verification.
4. Do not manually mark email verified without trusted evidence.
5. Queue transactional notifications for retry.
6. Confirm OAuth redirect URLs and callback domains.

## 8. Secret rotation

1. Identify affected secret and all consuming services.
2. Add replacement secret to secret manager.
3. Deploy consumers using new secret.
4. Verify successful traffic.
5. Revoke old secret.
6. Check logs for accidental exposure.
7. Update secret inventory and rotation date.

## 9. Account deletion request

1. Verify user identity and required OTP confirmation.
2. Record deletion request and deadline.
3. Identify related profile, chats, notes, embeddings, files, notifications and device subscriptions.
4. Apply retention/legal hold rules to financial and audit records.
5. Delete or anonymize eligible data.
6. Delete storage objects and vector chunks.
7. Delete/revoke Supabase Auth identity at the approved point.
8. Verify no active access remains.
9. Record completion without retaining unnecessary personal content.
