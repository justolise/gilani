# Staging Acceptance, Soak Test and Rollback Runbook

## Purpose and release boundary

Use this runbook to validate a candidate GilaniAI release in an isolated staging environment before production approval. It does not authorize a production deployment, database migration, payment test, or data cutover.

The staging environment must have its own:

- API deployment and immutable image/commit SHA;
- PostgreSQL database and migration credentials;
- Redis instance;
- Supabase Auth project and synthetic accounts;
- object-storage bucket;
- email/SMS sandbox credentials and test destinations;
- M-Pesa sandbox credentials and callback URL;
- secrets and callback allowlists.

Do not copy real learner records or production JWTs into staging. Use synthetic learners, teachers, and admins only. Do not use a production payment provider, production storage bucket, or production notification destination during these checks.

## 1. Release candidate and preflight

Record the following in the release evidence:

- candidate Git SHA and container image digest;
- API, web, site, worker and Android build identifiers;
- migration revision before and after deployment;
- staging database/Redis/Auth project identifiers (not credentials);
- operator and test window;
- CI workflow and job links.

Before testing:

1. Confirm the candidate commit has all required PR CI jobs green.
2. Confirm staging secrets are loaded from the staging secret manager and no production secrets are present.
3. Confirm the staging API is HTTPS and has a hostname label of `staging`, `stage`, or `preview`.
4. Confirm the API's configured allowed origin exactly matches the staging API origin.
5. Confirm PostgreSQL backups and a disposable restore target are available.
6. Confirm queue workers are running and the notification/payment providers are in sandbox mode.
7. Confirm `OUTBOX_WORKER_LOGIN_ROLE` is a dedicated non-admin login and `OUTBOX_WORKER_DATABASE_URL` uses that login and points to the staging database. In the combined Render supervisor layout, verify the URL is passed only to the Arq child and stripped from Uvicorn.
7. Confirm synthetic accounts have only their intended roles. Teacher accounts must have approved teacher status and only the required synthetic assignments.

Do not continue when any preflight item is unknown.

## 2. Deploy and migrate staging

1. Deploy the candidate API and worker image by immutable digest.
2. Before applying migration `0041_worker_login_isolation`, provision the dedicated worker login and set `OUTBOX_WORKER_LOGIN_ROLE` for the migration runner and worker process. Set `OUTBOX_WORKER_DATABASE_URL` in the worker environment; with the combined Render supervisor, the supervisor forwards it only to Arq and removes it from Uvicorn. The worker URL must use the configured login and target the same staging database.
3. Apply Alembic migrations using the staging-only migration URL:
   `cd apps/api && uv run --locked alembic upgrade head`.
4. Record the resulting Alembic revision (expected head: `0041_worker_login_isolation`).
5. Deploy the matching web and Astro site assets.
6. Verify the configured API origin and public-site origins.
7. Do not run destructive downgrade migrations as a rollback shortcut.

## 3. Role and API smoke checks

Create three synthetic accounts before the run:

- a student with a verified email;
- an approved teacher with at least one accepted synthetic student assignment;
- an admin with the minimum required administrative permissions.

Write their short-lived staging JWTs to a private file, one token per line. Protect it with mode `0600`; never paste tokens into terminal history, CI logs, issue comments or release evidence.

Run:

```bash
export GILANI_STAGING_CONFIRM=STAGING
export GILANI_STAGING_API_ORIGIN='https://staging-api.example.test'
export GILANI_STAGING_ALLOWED_ORIGIN='https://staging-api.example.test'
export GILANI_STAGING_STUDENT_TOKEN='...'
export GILANI_STAGING_TEACHER_TOKEN='...'
export GILANI_STAGING_ADMIN_TOKEN='...'
bash scripts/staging-smoke.sh
```

The script performs GET-only checks for API liveness/readiness, PostgreSQL and Redis, student workspace endpoints, teacher assignments, admin operations, role resolution, and cross-role 403 responses. It does not create learner content or modify application state.

Replace the example origin with the exact staging origin. Do not use a production origin. Clear the token environment variables after the run.

Acceptance:

- every expected endpoint returns its documented success status;
- readiness reports PostgreSQL and Redis as healthy;
- `/v1/me` resolves the expected role for each synthetic token;
- student requests to teacher/admin routes and teacher requests to admin/student-only routes are denied with 403;
- no 5xx response, unexpected redirect, or token leak occurs.

A successful script run validates endpoint reachability and role boundaries; it is not a substitute for the RLS integration suite or full user-journey tests.

## 4. Cross-role student–teacher journey

The GET-only role smoke test does not prove that the relationship lifecycle works end to end. Run the separate mutating journey against staging with an isolated synthetic pair:

- a verified, approved **independent** teacher with no pending/active relationship to the test student;
- an active student with a verified email and the student role.

This script creates a pending relationship, confirms that the student can see it, accepts it as the student, verifies that the teacher sees the accepted learner, reads only the learner's aggregate progress, ends the relationship as the student, and verifies that the teacher can no longer read progress. It also verifies the cross-role 403 boundaries. The script attempts to revoke the relationship on failure.

```bash
export GILANI_STAGING_CONFIRM=STAGING
export GILANI_STAGING_API_ORIGIN='https://staging-api.example.test'
export GILANI_STAGING_ALLOWED_ORIGIN='https://staging-api.example.test'
export GILANI_STAGING_TEACHER_TOKEN='...'
export GILANI_STAGING_STUDENT_TOKEN='...'
export GILANI_STAGING_STUDENT_EMAIL='synthetic-student@example.test'
bash scripts/staging-journey-smoke.sh
```

The repository also provides a manual GitHub Actions workflow named **Staging Role Acceptance**. Configure the protected GitHub environment named `staging` with these environment variables:

- `GILANI_STAGING_API_ORIGIN`
- `GILANI_STAGING_ALLOWED_ORIGIN`
- `GILANI_STAGING_STUDENT_EMAIL`

Configure these environment secrets:

- `GILANI_STAGING_STUDENT_TOKEN`
- `GILANI_STAGING_TEACHER_TOKEN`
- `GILANI_STAGING_ADMIN_TOKEN`

Then open Actions → Staging Role Acceptance → Run workflow, select the `STAGING` confirmation, and run it against the staging environment. The workflow performs the read-only three-role smoke checks first, followed by the mutating synthetic student–teacher journey. Environment protection rules should require an authorized reviewer before the job receives its staging secrets.

This test intentionally creates notification and audit records. The teacher relationship is ended before successful exit; the audit/notification records remain as expected operational history. Use a fresh synthetic student/teacher pair, never a real learner. Do not run this mutating journey against production.

## 5. Controlled chat load and soak test

The Locust scenario creates one synthetic thread per virtual user, sends one short chat turn, measures time to first text delta and total stream delivery, then deletes the test thread. It requires unique synthetic student JWTs.

Prepare a private token file with one unique staging JWT per virtual user. Use a small pilot before increasing concurrency.

Example pilot (20 synthetic users for 5 minutes):

```bash
chmod 600 /secure/staging/student-jwts.txt
GILANI_LOAD_TEST_CONFIRM=STAGING \
GILANI_LOAD_TEST_ALLOWED_HOST='https://staging-api.example.test' \
GILANI_LOAD_TEST_TOKENS_FILE='/secure/staging/student-jwts.txt' \
GILANI_LOAD_TEST_EXPECTED_USERS=20 \
locust -f tests/load/locustfile.py \
  --host 'https://staging-api.example.test' \
  --headless --users 20 --spawn-rate 2 --run-time 5m \
  --csv /tmp/gilani-staging-pilot
```

Increase load only after the pilot is healthy and the on-call operator agrees to the next step. Use a controlled 30–60 minute soak at the expected launch concurrency. Do not use a large user count merely because the token pool allows it.

Monitor and record:

- chat time-to-first-text-delta p50/p95/p99;
- total stream delivery p50/p95/p99;
- API error and timeout rate;
- PostgreSQL query latency, pool wait, active connections and saturation;
- Redis latency, errors and memory;
- worker queue depth, oldest job age, retries and dead-letter count;
- CPU/memory for API and worker instances;
- model-provider latency, token usage and cost;
- payment callback and notification outbox health.

The product's chat TTFT target is below 1.5 seconds at p50 under a defined model/network test profile. Record the model, region, concurrency and network conditions alongside the result. Do not claim this target is met from a different workload or provider profile.

Stop the test immediately if there is unexpected production traffic, cross-account data exposure, payment fulfilment, sustained provider errors, uncontrolled cost, database saturation, queue growth without recovery, or a staging/production configuration mismatch.

## 6. Backup and isolated restore drill

Run the encrypted backup script only against the staging database for this acceptance exercise:

```bash
DATABASE_MIGRATION_URL='...' \
BACKUP_ENCRYPTION_KEY_FILE='/secure/staging/backup-passphrase' \
BACKUP_S3_URI='s3://private-staging-backups/gilaniai' \
bash scripts/backup-postgres.sh
```

Verify that the encrypted dump and checksum are present in the private staging backup location. Do not copy the encryption key into the backup bucket or release evidence.

Download one backup into a protected temporary directory and restore it into a newly created, empty, disposable staging PostgreSQL database.

**Important:** `pg_dump` is a database-level dump. The backup script deliberately uses `--no-owner --no-acl`; it does not back up PostgreSQL cluster roles, role passwords, ownership, or grants. Before running the restore script, provision the required database roles (`gilani_owner`, `gilani_migrator`, `gilani_runtime`, and the dedicated `OUTBOX_WORKER_LOGIN_ROLE`) and any required cluster-level settings using the approved database bootstrap procedure. Ensure the disposable database has the required PostgreSQL version and can install `vector`. Do not copy production role credentials into staging.

```bash
BACKUP_FILE='/secure/restore-drill/gilani-postgres-YYYYMMDDTHHMMSSZ.dump.gpg' \
BACKUP_ENCRYPTION_KEY_FILE='/secure/staging/backup-passphrase' \
RESTORE_DATABASE_URL='postgresql://restore_user:...@staging-db.example.test/gilani_restore_drill' \
RESTORE_TARGET_CONFIRM=EMPTY_DISPOSABLE_DATABASE \
bash scripts/restore-postgres-drill.sh
```

After restore:

1. Apply/verify the expected Alembic revision without destructive changes.
2. Verify required extensions, schemas, roles, grants, sequences, RLS policies and indexes.
3. Run PostgreSQL/pgvector integration and RLS isolation tests against the restored database.
4. Compare expected table counts and selected non-sensitive synthetic fixtures.
5. Run the staging API smoke checks against an API connected to the restored database.
6. Record achieved recovery point and restore duration.

A restore drill is not passed merely because `pg_restore` exits successfully.

## 7. Functional and security acceptance

Run the existing CI/API/RLS suites and verify these journeys manually or through the approved E2E suite using synthetic accounts:

- student registration/provisioning, login, logout and onboarding;
- student chat streaming, thread history, retry and deletion;
- note upload, processing, retrieval, retry and deletion;
- quiz generation, attempt submission and progress;
- study-plan generation and task completion;
- teacher application, admin approval, school verification and membership;
- student-initiated teacher relationship acceptance/revocation;
- teacher learner roster and aggregate progress limited to accepted assignments;
- escalation creation, claim, review and resolution with scoped access;
- admin role/status changes with audit history;
- plan display, M-Pesa sandbox initiation/callback/idempotent fulfilment and receipt retry;
- account export and OTP-confirmed deletion lifecycle;
- web/mobile attachment upload, retry and history parity.

Negative authorization cases are mandatory: unauthenticated, student owner/non-owner, teacher assigned/unassigned, pending/revoked relationship, suspended school/teacher, admin, disabled user, expired/revoked token, and forged client role. Run database tests under the restricted runtime role, never only as a superuser.

## 8. Rollback and recovery

Rollback is an application release operation, not an automatic database downgrade.

1. Stop rollout and pause further traffic shifting.
2. Identify the last known-good immutable API/web/site/worker artifacts.
3. Preserve logs, request IDs, queue state and payment callback evidence.
4. If the schema changes are backward-compatible, redeploy the previous application artifacts while keeping the additive database migration in place.
5. Verify readiness, login, student chat, teacher authorization and admin access.
6. Inspect pending outbox events and worker retries; do not discard durable jobs.
7. Reconcile payment provider state, payment rows, wallet ledger and fulfilment markers before resuming payment traffic.
8. If the candidate wrote data that the previous release cannot read, do not blindly roll back the database. Stop writes and use a reviewed forward-fix or a controlled data reconciliation plan.
9. Keep the source database and backups intact until the rollback window is formally closed.
10. Record the incident, decision, affected SHA, recovery time and follow-up actions.

Never disable RLS, weaken JWT validation, manually credit a wallet, delete payment/audit history, or point a live application at an unverified restore to recover availability.

## 9. Release sign-off

The release is eligible for production review only when all of the following are evidenced:

- required PR CI jobs are green for the exact candidate SHA;
- staging smoke checks pass for all three roles and negative authorization cases;
- functional journeys pass on web and Android;
- RLS and PostgreSQL integration checks pass;
- controlled load/soak test has no unexplained error growth or resource saturation;
- TTFT and API latency results are recorded with test conditions;
- backup restore drill and data-integrity checks pass;
- payment sandbox idempotency and notification retry checks pass;
- rollback artifacts and operator ownership are confirmed;
- product/security/operations sign-off is recorded.

This runbook records validation criteria only. Passing it does not authorize a production cutover; production approval is a separate explicit decision.
