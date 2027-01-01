# GilaniAI — Staging Environment Specification

## 1. Isolation Rules

- Staging MUST NOT share `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `REDIS_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, S3 buckets, or M-Pesa production credentials with production.
- Use separate PostgreSQL connection identities: API login `gilani_api` (which inherits privileges from the NOLOGIN group role `gilani_runtime`), a trusted administrative migration login for the initial historical migrations, and dedicated worker login `gilani_worker_login`. After audited ownership reconciliation, future migrations may use `gilani_migrator` with `DATABASE_MIGRATION_ROLE=gilani_owner`. The API and migration identities must not be members of either worker role.
- The dedicated worker login must be `LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS`, have no unrelated role memberships or protected-object ownership before migration `0041`, and receive only the two worker-role memberships from that migration.
- The API connection must use `gilani_api`; `gilani_runtime` is a NOLOGIN privilege-group role and must never be used as a connection username.
- For the initial staging migration sequence, use a trusted administrative `DATABASE_MIGRATION_URL` with `DATABASE_MIGRATION_ROLE` empty. Do not use `gilani_migrator` until verified application-object ownership has been reconciled and migration execution under `gilani_owner` has been tested.

## 2. Proposed Hostnames

- Public site: `https://staging.gilaniai.site`
- Web app: `https://app-staging.gilaniai.site`
- API: `https://api-staging.gilaniai.site`

## 3. Required Staging Environment Variables

| Variable                                                                                                                              | Purpose                                                                            |
| ------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `ENVIRONMENT`                                                                                                                         | Set to `staging`                                                                   |
| `APP_URL`                                                                                                                             | `https://app-staging.gilaniai.site`                                                |
| `ALLOWED_ORIGINS`                                                                                                                     | `["https://staging.gilaniai.site","https://app-staging.gilaniai.site"]`            |
| `DATABASE_URL`                                                                                                                        | Staging PostgreSQL API login (`gilani_api`), which inherits `gilani_runtime` privileges |
| `DATABASE_MIGRATION_URL`                                                                                                               | Staging PostgreSQL migration connection only                                       |
| `DATABASE_MIGRATION_ROLE`                                                                                                              | Leave empty for one-time migrations through 0042; use `gilani_owner` only after audited ownership reconciliation |
| `OUTBOX_WORKER_LOGIN_ROLE`                                                                                                             | Dedicated worker login role; set for migration runner and Arq worker               |
| `OUTBOX_WORKER_DATABASE_URL`                                                                                                           | Dedicated URL; supervisor forwards only to Arq child, never Uvicorn                 |
| `REDIS_URL` / `ARQ_REDIS_URL`                                                                                                         | Isolated staging Redis / Render Key Value                                          |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY`                                                                                               | Isolated staging Supabase Auth & Storage                                           |
| `AUTH_ISSUER` / `AUTH_AUDIENCE` / `AUTH_JWKS_URL` / `AUTH_JWT_SECRET`                                                                 | Staging JWT verification settings                                                  |
| `MPESA_ENV`                                                                                                                           | `sandbox`                                                                          |
| `MPESA_CONSUMER_KEY` / `MPESA_CONSUMER_SECRET` / `MPESA_SHORTCODE` / `MPESA_PASSKEY` / `MPESA_CALLBACK_URL` / `MPESA_CALLBACK_SECRET` | M-Pesa Daraja sandbox credentials                                                  |
| `AI_BILLING_ENABLED` / `AI_MODEL_ROUTING_ENABLED`                                                                                     | Keep `false` until model catalog, price versions, and plan entitlements are seeded |
| `GEMINI_API_KEY` / `RESEND_API_KEY` / `VAPID_*`                                                                                       | Staging AI, email, and push credentials                                            |

## 4. Database Security Boundary (Account Deletion & Outbox)

- Migration `0040_deletion_lifecycle_rls` creates the non-login, `NOBYPASSRLS` worker roles. Migration `0041_worker_login_isolation` grants them only to the dedicated `OUTBOX_WORKER_LOGIN_ROLE`; they are never granted to `gilani_runtime` or the migration login.
- `OUTBOX_WORKER_DATABASE_URL` must use the dedicated worker login and target the same isolated staging database as the API. In the combined Render `api.run_services` layout, configure it on the supervisor; the supervisor passes it to Arq and removes it from the Uvicorn child. With separate services, configure it only on the Arq service. The API process must never receive it.
- `identity.account_deletion_requests` tracks the durable lifecycle (`queued -> processing -> retry_wait -> completed / failed`) independently of `commerce.outbox_events`.
- Unauthenticated `GET /v1/settings/deletion-status` calls `SECURITY DEFINER` function `identity.get_account_deletion_status_by_token_hash(text)` rather than reading raw `outbox_events` or `account_deletion_requests`.
