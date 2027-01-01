# GilaniAI Production Readiness

**Last reconciled:** 31 December 2026  
**Repository:** `justolise/gilani`  
**Baseline main commit:** `94db30ab8fd79e8ce6de27ec2c6b71508bd105ab`  
**Current readiness work:** PR #247, branch `feature/staging-acceptance-readiness-clean`

This document is the authoritative list of work still required before a production cutover. It distinguishes source-code implementation from staging verification and external production acceptance. A feature is not production-ready merely because its unit tests pass.

## Verified baseline

The 27 December baseline commit (`1340824b757c5d00e567294eea85a81671cd3a86`) had successful push-triggered CI runs [52095355546](https://github.com/justolise/gilani/actions/runs/52095355546) and [52095355580](https://github.com/justolise/gilani/actions/runs/52095355580), completed on 27 December 2026:

- JavaScript quality and builds: passed (TypeScript, ESLint, rendering tests, Astro build, sitemap validation and Vite build).
- Python API: 361 passed, 3 skipped; Ruff and Pyright passed.
- PostgreSQL/pgvector and Redis integration: 2 passed; Alembic migrations and RLS/pgvector checks passed.
- All three CI jobs concluded successfully.

The workflow log still reports upstream Node.js 20 deprecation warnings from older GitHub Actions versions. They are warnings, not failed checks; this branch updates the affected action major versions.

## Current candidate verification

PR #247's current source tree has passed the full repository CI gate:

- Python API: 714 passed, 27 skipped; Ruff, formatting and Pyright passed with no test warnings.
- PostgreSQL/pgvector: migrations through `0041_worker_login_isolation`, RLS isolation and teacher/student integration tests passed.
- JavaScript/web/mobile builds, including the Android bundle smoke, passed.
- OpenAPI contract generation, runtime dependency review and browser E2E passed.

The final consolidated commit must rerun CI for its exact head. These results verify repository code, not a deployed staging environment.

Staging is not provisioned. No staging acceptance, live database migration, secret change or deployment has been performed.

## Reconciliation of the previous board

| Workstream | Repository evidence | Current status |
|---|---|---|
| FE-MIG-01 — centralized web API client | `apps/web/src/api/client.ts` and `endpoints.ts`; frontend parity document states all browser requests use the client | Ported; live role smoke checks still required |
| FE-MIG-02 — student, teacher and admin UI | Role-protected React Router routes, lazy-loaded pages, PWA assets, Capacitor config and `docs/frontend/` checklists exist | Ported; staging and Android regression still required |
| SITE-01 — Astro content and SEO | Astro content collections, `SEOHead.astro`, canonical URL helpers, JSON-LD and sitemap validation are present | Ported; verify deployed domain/redirects after staging |
| PROD-SEC-01 — Daraja callback IP controls | API callback supports `MPESA_ALLOWED_IPS` and `MPESA_TRUSTED_PROXY_IPS`; no CIDR values should be guessed | Code support present; proxy/provider configuration blocked |
| PROD-SOAK — 1,000-user SSE load test | Staging-only Locust harness is implemented and guarded in CI | Harness validated; live execution pending staging and synthetic accounts |
| PROD-BACKUP — scheduled backups | Encrypted PostgreSQL backup and guarded restore-drill scripts are added in this branch | Scripts added; scheduler, bucket lifecycle and successful restore drill pending |
| PROD-DB-SNAPSHOT — live Supabase schema reconciliation | Local Alembic baseline and RLS checks exist; this PR adds a read-only catalog snapshot runner and SQL inventory | Blocked on owner-run snapshot and reconciliation against live production DB |
| PROD-DARAJA — live Safaricom certification | Sandbox/mock tests exist; no live certification evidence is available | Blocked on Safaricom approval and production credentials |
| PROD-STAGING — full end-to-end validation | Repository CI passes; no staging services or signed-off acceptance record exist | Blocked: staging is not provisioned |
| PROD-ANDROID — Android regression | Android bundle smoke passes in CI; no physical-device evidence exists | Manual device regression and EAS release build pending |
| PROD-ROLLBACK — rollback rehearsal | Rollback procedure is documented; no rehearsal evidence is present | Not started |
| PRIV-RETENTION — deletion retention and legal hold | Technical deletion lifecycle and worker isolation are implemented | Blocked on approved retention periods and legal-hold policy |
| PROD-CUT — DNS and production cutover | Deployment/domain assignment and data reconciliation gates remain | Blocked by the prerequisites below |

## Repository-side preparation on main and in the current readiness PR

### 0. Read-only production schema snapshot

This PR adds:

- `scripts/capture-schema-snapshot.sh`
- `scripts/write-pg-service-file.py`
- `scripts/supabase-schema-snapshot.sql`

The runner converts `SCHEMA_SNAPSHOT_DATABASE_URL` into a temporary libpq service file (mode `0600` inside a mode `0700` directory), removes the URI from the environment before launching `psql`, and does not put the password in process arguments. TLS is required by default; only `require`, `verify-ca`, and `verify-full` are accepted. It enforces PostgreSQL read-only mode, statement/lock timeouts, and writes a private local report (directory mode `0700`, file mode `0600`). The SQL reads catalog metadata only: schemas, extensions, role attributes and memberships, table owners and RLS flags, columns, constraints, indexes, enum types, policies, table/schema/default grants, triggers, functions/procedures, views, materialized views and (when pg_cron is installed) scheduled jobs. It does not select application table rows or role password hashes. The service-file helper rejects insecure TLS modes, unsupported connection options and attempts to overwrite an existing private service file.

Run it from the repository root after arranging a read-only connection string locally:

```bash
export SCHEMA_SNAPSHOT_DATABASE_URL='postgresql://<read-only-user>:<password>@<host>:5432/<database>?sslmode=require'
scripts/capture-schema-snapshot.sh
```

Do not paste the connection string into chat, commit it, or put it in a shell history entry on a shared machine. Prefer a protected environment file or secret manager. Review function and view definitions before sharing the resulting report; legacy routines can contain hard-coded literals. Store the unredacted report only in an approved private location. The snapshot is an inventory, not an automated proof of parity.

Compare the report with `apps/api/alembic/versions/` and `apps/api/src/api/db/models/`. Record each difference as one of: expected provider-specific object, missing migration, incompatible definition, permission/RLS mismatch, or unresolved. Pay particular attention to `learning.message_feedback`, RLS force/enabled state, ownership and grants, extensions/schema placement, trigger functions, and scheduled jobs. Do not generate or run a production migration from the snapshot.

### 1. Staging SSE load harness

Files:

- `tests/load/locustfile.py`
- `tests/load/requirements.txt`

The harness requires all of the following before it will run:

- `GILANI_LOAD_TEST_CONFIRM=STAGING`
- `GILANI_LOAD_TEST_ALLOWED_HOST` set to the exact staging API origin
- `--host` exactly matching that origin and using HTTPS
- `GILANI_LOAD_TEST_TOKENS_FILE` pointing to a regular, non-symlink file owned by the load-test operator, with mode `0400` or `0600`, containing one unique synthetic staging student JWT per line
- `GILANI_LOAD_TEST_EXPECTED_USERS` matching the Locust `-u` user count (default: `1000`)

Before creating any test data, the harness verifies the exact HTTPS origin, refuses known production origins, requires a single-process Locust runner, checks that the JWT pool is unique and large enough, and confirms every token resolves to the `student` role through `/v1/me`. Each virtual user creates one thread, sends one chat turn, records full stream duration and a separate first-text-delta timing metric, then deletes its synthetic thread on stop. Cleanup failures are visible in the Locust report. It does not disable rate limits or safety checks, and it does not support distributed Locust workers because each process would otherwise reuse the same token pool.

Example:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r tests/load/requirements.txt

export GILANI_LOAD_TEST_CONFIRM=STAGING
export GILANI_LOAD_TEST_ALLOWED_HOST=https://<staging-api-origin>
export GILANI_LOAD_TEST_TOKENS_FILE=/secure/path/staging-student-jwts.txt
export GILANI_LOAD_TEST_EXPECTED_USERS=1000

locust -f tests/load/locustfile.py \
  --host "$GILANI_LOAD_TEST_ALLOWED_HOST" \
  --headless -u 1000 -r 50 \
  --run-time 10m \
  --csv results/gilani-staging-1000
```

Use at least 1,000 distinct synthetic student accounts/JWTs for a 1,000-user run; keep the token file outside the repository with restrictive file permissions. Use sufficient test quotas and an AI provider budget approved for load testing. Do not run this against production. Before calling the soak gate passed, retain the Locust report and correlate API p95/p99 latency, time-to-first-token, error rate, DB pool saturation, Redis latency, queue depth and provider throttling. Agree the pass thresholds before execution.

### 2. Guarded student, teacher and admin staging smoke checks

File:

- `scripts/staging-smoke.sh`

The smoke runner performs GET-only checks against the isolated staging API. It verifies liveness/readiness, PostgreSQL and Redis availability, student workspace endpoints, teacher assignment endpoints, admin operations, role resolution, and cross-role 403 boundaries. It does not submit learner content, change memberships, trigger payments, or send notifications. Use pre-provisioned synthetic accounts: normal authentication/profile/settings provisioning may occur on a first authenticated request.

Required environment:

- `GILANI_STAGING_CONFIRM=STAGING`
- `GILANI_STAGING_API_ORIGIN` — HTTPS API origin with no path or credentials.
- `GILANI_STAGING_ALLOWED_ORIGIN` — exact approved staging origin; must match the API origin.
- `GILANI_STAGING_STUDENT_TOKEN` — synthetic staging student JWT.
- `GILANI_STAGING_TEACHER_TOKEN` — verified synthetic staging teacher JWT.
- `GILANI_STAGING_ADMIN_TOKEN` — synthetic staging administrator JWT.

Supply tokens through a protected secret manager or an owner-controlled shell environment. Do not put real learner tokens or production tokens in the repository, command history, CI logs, or chat. The script rejects known production GilaniAI domains and refuses an origin that does not exactly match the approved allowlist.

Example:

```bash
export GILANI_STAGING_CONFIRM=STAGING
export GILANI_STAGING_API_ORIGIN=https://<staging-api-origin>
export GILANI_STAGING_ALLOWED_ORIGIN=https://<staging-api-origin>
export GILANI_STAGING_STUDENT_TOKEN='<synthetic-student-jwt>'
export GILANI_STAGING_TEACHER_TOKEN='<verified-synthetic-teacher-jwt>'
export GILANI_STAGING_ADMIN_TOKEN='<synthetic-admin-jwt>'

bash scripts/staging-smoke.sh
```

CI validates shell syntax and tests the production-domain and origin-allowlist refusal paths. The schema-snapshot connection helper has standard-library tests for credential encoding, private file permissions, TLS enforcement, unsupported options and overwrite refusal. A successful CI guard test is not evidence that a live staging environment has passed. Retain the smoke output with the staging release evidence and separately complete the device, payment sandbox, load, backup/restore and rollback gates below.

### 3. Encrypted PostgreSQL backup and restore drill

Files:

- `scripts/backup-postgres.sh`
- `scripts/restore-postgres-drill.sh`

The backup script converts `DATABASE_MIGRATION_URL` into the same private libpq service-file format used by the schema snapshot runner, so the database password is not placed in the `pg_dump` process arguments. TLS is required. It uses `pg_dump` custom format, encrypts the dump with GPG AES-256 before persistent storage, writes a SHA-256 checksum, uploads the encrypted artifacts to a private S3 URI with server-side encryption, and prunes local backups by retention age. The encryption-key file must be a regular file owned by the backup identity with no group/other permissions; the local backup directory is forced to mode `0700` and cannot be a symlink.

Required environment:

- `DATABASE_MIGRATION_URL` — a libpq-compatible `postgres://` or `postgresql://` URI; SQLAlchemy driver-qualified URLs and arbitrary query options are rejected.
- `BACKUP_ENCRYPTION_KEY_FILE` — secret-managed regular file, owned by the backup identity and mode `0400` or `0600`
- `BACKUP_S3_URI` — private S3 bucket/prefix
- Optional: `BACKUP_LOCAL_DIR` (default `/var/backups/gilaniai`)
- Optional: `BACKUP_RETENTION_DAYS` (default `14`)

Example scheduler command (run only after provisioning the host, secret file and bucket):

```cron
17 2 * * * /opt/gilaniai/scripts/backup-postgres.sh >> /var/log/gilaniai-backup.log 2>&1
```

Configure an S3 lifecycle policy separately to expire old remote backup objects. Use an IAM role or workload identity for S3 access; do not place cloud credentials in the script or repository.

For a restore drill, download both the encrypted dump and its `.sha256` file, provision an empty disposable PostgreSQL database with the required extensions, and record its exact hostname, port and database name. The restore runner uses the private libpq service-file helper, verifies the configured host, port and database allowlists, and does not pass the database password in `psql` or `pg_restore` arguments. It permits `sslmode=disable` only for an explicitly configured loopback target; remote targets must use TLS. Then run:

```bash
BACKUP_FILE=/secure/path/gilani-postgres-<timestamp>.dump.gpg \
BACKUP_ENCRYPTION_KEY_FILE=/secure/path/backup-passphrase \
RESTORE_DATABASE_URL='postgresql://<restore-user>:<password>@<restore-host>/<empty-db>?sslmode=require' \
RESTORE_TARGET_ALLOWED_HOST='<exact-restore-host>' \
RESTORE_TARGET_ALLOWED_PORT='5432' \
RESTORE_TARGET_ALLOWED_DATABASE='<exact-empty-database-name>' \
RESTORE_TARGET_CONFIRM=EMPTY_DISPOSABLE_DATABASE \
  scripts/restore-postgres-drill.sh
```

The restore script refuses to run without explicit confirmation, a matching checksum, an exact host/port/database allowlist and an empty target database. For a local disposable database only, use `localhost` or a loopback IP, set the exact host/port/database allowlists, and specify `?sslmode=disable`; the helper rejects plaintext connections to remote hosts. The script does not restore cluster-wide roles or passwords; provision least-privilege roles and grants through the approved infrastructure process. Record restore duration, recovery point, table counts, extensions, RLS checks and application smoke-test results. Do not mark backup readiness complete until both scheduled backup and restore rehearsal succeed.

### 4. Daraja callback IP configuration

The callback handler already supports source allowlisting and trusted-proxy parsing. Configure the values only after obtaining the current official Safaricom callback ranges and the actual hosting reverse-proxy peer ranges:

- `MPESA_ALLOWED_IPS`: comma-separated Safaricom source IPs/CIDRs.
- `MPESA_TRUSTED_PROXY_IPS`: comma-separated immediate proxy peer IPs/CIDRs.

Apply the allowlist at the reverse proxy/firewall as well as retaining application-level validation. Never trust arbitrary `X-Forwarded-For` values and never populate either variable with guessed CIDRs. The callback secret remains independently required in production.

The step-by-step operator checklist is maintained in [Phase 1 — Database Reconciliation and Staging Preparation](phase-1/database-reconciliation.md).

## External gates still requiring owner/provider action

1. **Live database snapshot:** grant read-only access to the production Supabase database long enough to export schemas, extensions, roles, grants, RLS policies, triggers, functions, views and scheduled jobs. Reconcile every difference against the local Alembic baseline, especially `message_feedback`.
2. **Safaricom production certification:** obtain production Daraja credentials, confirm callback registration and complete provider certification. Verify callback replay and transaction-status reconciliation with real provider responses.
3. **Staging environment:** provision isolated PostgreSQL/pgvector, Redis, storage, auth, email/SMS and AI credentials. Use synthetic data only.
4. **Production backup operation:** provision the secret file, private bucket, IAM identity and lifecycle policy; run scheduled backups and a restore rehearsal.
5. **Android:** install the staging build on supported Android versions and test login/deep links, API origin, file upload, SSE lifecycle, back navigation, notifications and logout.
6. **Rollback:** rehearse reverting web/API/site to the previous known-good deployment while preserving database writes and payment idempotency.
7. **Cutover:** only after all above gates pass, approve DNS changes, traffic draining, final replication/catch-up, smoke tests and monitoring.

## Cutover acceptance checklist

- [ ] Production schema snapshot reconciled and approved.
- [ ] Staging end-to-end tests pass for student, teacher and admin roles.
- [ ] 1,000-user SSE load/soak report meets agreed latency and error thresholds.
- [ ] Backup schedule is active and encrypted off-host backups are verified.
- [ ] Restore drill passes, with measured RPO/RTO and RLS/pgvector validation.
- [ ] Daraja production certification and callback allowlisting are complete.
- [ ] Android regression sign-off recorded.
- [ ] Rollback rehearsal passes.
- [ ] Vercel/hosting deployment aliases, custom domains, TLS, redirects and API origins are verified against the actual active deployments.
- [ ] Payment reconciliation, support ownership and monitoring/alerting are ready.
- [ ] Explicit production cutover approval is recorded.

**No production deployment, DNS change, credential change, database migration or cutover is performed by this branch.**
