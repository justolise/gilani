# GilaniAI — Staging Environment Specification

## 1. Isolation Rules

- Staging MUST NOT share `DATABASE_URL`, `DATABASE_MIGRATION_URL`, `REDIS_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, S3 buckets, or M-Pesa production credentials with production.
- Use separate runtime (`gilani_runtime`, `NOBYPASSRLS`) and migration/worker (`DATABASE_MIGRATION_ROLE` with `gilani_outbox_worker` and `gilani_account_deletion_worker` membership) database credentials.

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
| `DATABASE_URL`                                                                                                                        | Staging PostgreSQL runtime connection (`gilani_runtime`)                           |
| `DATABASE_MIGRATION_URL`                                                                                                              | Staging PostgreSQL migration/worker connection                                     |
| `DATABASE_MIGRATION_ROLE`                                                                                                             | Dedicated migration owner role                                                     |
| `REDIS_URL` / `ARQ_REDIS_URL`                                                                                                         | Isolated staging Redis / Render Key Value                                          |
| `SUPABASE_URL` / `SUPABASE_SERVICE_KEY`                                                                                               | Isolated staging Supabase Auth & Storage                                           |
| `AUTH_ISSUER` / `AUTH_AUDIENCE` / `AUTH_JWKS_URL` / `AUTH_JWT_SECRET`                                                                 | Staging JWT verification settings                                                  |
| `MPESA_ENV`                                                                                                                           | `sandbox`                                                                          |
| `MPESA_CONSUMER_KEY` / `MPESA_CONSUMER_SECRET` / `MPESA_SHORTCODE` / `MPESA_PASSKEY` / `MPESA_CALLBACK_URL` / `MPESA_CALLBACK_SECRET` | M-Pesa Daraja sandbox credentials                                                  |
| `AI_BILLING_ENABLED` / `AI_MODEL_ROUTING_ENABLED`                                                                                     | Keep `false` until model catalog, price versions, and plan entitlements are seeded |
| `GEMINI_API_KEY` / `RESEND_API_KEY` / `VAPID_*`                                                                                       | Staging AI, email, and push credentials                                            |

## 4. Database Security Boundary (Account Deletion & Outbox)

- Migration `0040_deletion_lifecycle_rls` creates non-login, `NOBYPASSRLS` roles `gilani_account_deletion_worker` and `gilani_outbox_worker`, granted only to the migration/worker role and **never** to `gilani_runtime`.
- `identity.account_deletion_requests` tracks the durable lifecycle (`queued -> processing -> retry_wait -> completed / failed`) independently of `commerce.outbox_events`.
- Unauthenticated `GET /v1/settings/deletion-status` calls `SECURITY DEFINER` function `identity.get_account_deletion_status_by_token_hash(text)` rather than reading raw `outbox_events` or `account_deletion_requests`.
