# GilaniAI PostgreSQL role provisioning — stage 1

## Purpose

This runbook provisions separate PostgreSQL identities without changing
existing application object ownership or table permissions.

| Role | Login | Purpose |
|---|---:|---|
| `gilani_owner` | No | Future owner of verified GilaniAI application objects |
| `gilani_migrator` | Yes | Dedicated deployment identity; can assume `gilani_owner` |
| `gilani_runtime` | No | Existing least-privilege API permission group |
| `gilani_api` | Yes | API connection identity; inherits `gilani_runtime` |
| `gilani_worker_login` | Yes | Dedicated worker connection identity |

The worker login name is intentionally fixed to `gilani_worker_login` in this
bootstrap. Configure `OUTBOX_WORKER_LOGIN_ROLE=gilani_worker_login` to match.
Migration 0041 grants this login membership in
`gilani_outbox_worker` and `gilani_account_deletion_worker`.

## Safety boundary

The bootstrap script:

- creates or normalizes only the five application roles above plus the existing
  `gilani_runtime` attributes;
- grants `gilani_runtime` to `gilani_api`;
- grants `gilani_owner` to `gilani_migrator`;
- grants database CONNECT to the three login roles;
- verifies that the worker login has no memberships before migration 0041.

It does **not**:

- transfer ownership of schemas, tables, sequences, functions or types;
- grant CREATE on application schemas or DML on application tables;
- grant `CREATEROLE`, `CREATEDB`, `BYPASSRLS` or superuser to application logins;
- grant either worker role to the worker login (migration 0041 does that);
- modify Supabase-managed roles, schemas or objects;
- change payment, wallet-ledger or audit permissions.

## Preconditions

1. Use an isolated staging database or a restored copy first.
2. Take and verify a database backup.
3. Connect as a trusted database administrator able to create roles and grant
   database CONNECT.
4. Confirm the target database is the intended GilaniAI database.
5. Confirm the current Alembic revision and that the migration branch contains
   `0040_deletion_lifecycle_rls` and
   `0041_worker_login_isolation`.

Do not run this against production until a staging restore and acceptance test
have passed and a separate production change has been explicitly approved.

## Apply the bootstrap

From the repository root:

```bash
psql "$DATABASE_ADMIN_URL" -v ON_ERROR_STOP=1 \
  -f scripts/db/bootstrap-roles.sql
```

Do not place a password in the SQL file, shell command, shell history, CI log or
repository. Set each login password interactively using `\password` in psql,
or use the provider's secure credential workflow:

```sql
\password gilani_api
\password gilani_migrator
\password gilani_worker_login
```

Store each credential only in the deployment secret manager.

## Migration ordering and connection variables

The bootstrap alone does not make `gilani_migrator` ready to run the historical
migration chain. Existing application objects are still owned by `postgres`,
and migrations 0040/0041 perform privileged role operations.

For the one-time migration sequence through head 0042:

1. Apply migrations through `0040_deletion_lifecycle_rls` using the trusted
   administrative migration connection.
2. Run `scripts/db/bootstrap-roles.sql` exactly once. Do not run it again
   after migration 0041, because that migration grants worker memberships.
3. Apply migrations through `0042_financial_roles` using the same trusted
   administrative migration connection.
4. Set `OUTBOX_WORKER_LOGIN_ROLE=gilani_worker_login` before migration 0041
   runs, and keep the worker process stopped until migrations 0041 and 0042
   have completed and the role/privilege checks have passed.

For this one-time historical migration sequence:

- `DATABASE_MIGRATION_URL` must use the trusted administrative login able to
  perform the role and grant operations in migrations 0040–0042;
- leave `DATABASE_MIGRATION_ROLE` empty (do not SET ROLE to
  `gilani_owner` or `gilani_migrator`);
- use an isolated staging database and a verified backup/restore point.

After migration 0041, configure the API connection as
`DATABASE_URL` using login `gilani_api`. The worker connection uses login
`gilani_worker_login` and must target the same database. Do not pass worker
credentials to the API process.

Do **not** switch `DATABASE_MIGRATION_URL` to `gilani_migrator` or set
`DATABASE_MIGRATION_ROLE=gilani_owner` yet. That becomes appropriate only
after the separate ownership-reconciliation stage has transferred the verified
application objects to `gilani_owner` and tested a migration under that role.

## Required verification

Run these checks against a staging database using the actual login identities:

```sql
SELECT
    rolname,
    rolcanlogin,
    rolinherit,
    rolsuper,
    rolcreatedb,
    rolcreaterole,
    rolreplication,
    rolbypassrls
FROM pg_roles
WHERE rolname IN (
    'gilani_owner',
    'gilani_migrator',
    'gilani_api',
    'gilani_runtime',
    'gilani_worker_login',
    'gilani_outbox_worker',
    'gilani_account_deletion_worker'
)
ORDER BY rolname;

SELECT
    member.rolname AS member_role,
    granted.rolname AS granted_role,
    membership.admin_option
FROM pg_auth_members AS membership
JOIN pg_roles AS member ON member.oid = membership.member
JOIN pg_roles AS granted ON granted.oid = membership.roleid
WHERE member.rolname IN (
    'gilani_api',
    'gilani_migrator',
    'gilani_worker_login'
)
ORDER BY member_role, granted_role;
```

Expected memberships after migration 0041:

- `gilani_api` → `gilani_runtime`;
- `gilani_migrator` → `gilani_owner`;
- `gilani_worker_login` → `gilani_outbox_worker`;
- `gilani_worker_login` → `gilani_account_deletion_worker`.

The worker login must remain `NOINHERIT`; worker code explicitly uses
`SET LOCAL ROLE` for each required worker operation. Do not grant worker roles
to the API login or `gilani_runtime`.

## Stage 2 is intentionally separate

Before ownership transfer, reconcile the live schema snapshot with tracked
migrations and classify every object in the application schemas. Transfer only
verified GilaniAI-owned objects. Never use blanket
`REASSIGN OWNED BY postgres TO gilani_owner`: that could transfer
Supabase-managed objects. The stage-2 change must explicitly cover schema,
table, sequence, function, type, view and default-privilege ownership, then
prove API and migration behavior on a restored database.

Migration `0042_financial_roles` applies the first financial-table privilege
hardening after worker-login isolation:

- `gilani_runtime` cannot UPDATE or DELETE wallet-ledger rows; it retains
  SELECT and INSERT.
- `gilani_runtime` can UPDATE only the approved payment lifecycle columns:
  `status`, `checkout_request_id`, `provider_receipt` and `updated_at`.
- The account-deletion worker can UPDATE only `phone_number` and
  `updated_at` on retained payment rows, and cannot read or update wallet
  ledger, subscriptions or wallet accounts.
- The existing immutable wallet-ledger trigger remains an independent control.

This is not a complete payment state-machine implementation or a complete
financial privilege audit. Validate the application write paths and payment
state transitions in staging before release. Do not treat a successful
migration as proof that every billing workflow is correct.
