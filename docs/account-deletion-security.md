# Account deletion security and worker operations

## Database identity boundary

The API and the outbox worker must use different PostgreSQL login identities.

- The API uses `DATABASE_URL` and its ordinary runtime login (normally
  `gilani_runtime`). This login must not be a member of either worker role.
- The Arq background worker uses `OUTBOX_WORKER_DATABASE_URL`. The API process must never receive this secret. In the Render free-tier layout, `api.run_services` is a supervisor: it passes worker-only variables to the Arq child and removes them from the Uvicorn child.
- API routes only enqueue an Arq job through Redis. The worker alone opens the privileged database connection.
- `OUTBOX_WORKER_LOGIN_ROLE` is the PostgreSQL login role used by that URL.
  The URL username must exactly match this setting.
- The login role must be a separate `LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS`
  role. It must not be `gilani_runtime`, the migration login, or the migration
  execution role.
- The migration grants this login membership in the two narrow, non-login roles:
  `gilani_outbox_worker` and `gilani_account_deletion_worker`. The worker
  explicitly uses `SET LOCAL ROLE` for each operation.
- The migration removes all other memberships in those worker roles. Do not
  grant either worker role to the API runtime login.

The worker refuses to run if the dedicated URL or login-role setting is absent,
if the URL username does not match, or if PostgreSQL does not allow the login
to assume the requested worker role. There is deliberately no fallback to the
API runtime connection or to `app.service_context`.

## Provisioning

Before applying the migration in an environment, a database administrator must
create a dedicated login role and set its password through the database
provider's secure credential mechanism. Example role attributes (replace the
role name as needed):

```sql
CREATE ROLE gilani_outbox_login
    LOGIN
    NOINHERIT
    NOSUPERUSER
    NOBYPASSRLS;
```

The dedicated login must not be a member of any other PostgreSQL roles, and no
other role may be a member of it. The migration rejects administrative
attributes and unexpected role memberships before granting the two worker roles.

Do not put a password in source control or in this document. Store the
connection URL in the deployment's secret manager.

Set `OUTBOX_WORKER_LOGIN_ROLE` for the migration runner and worker supervisor/process. Set
`OUTBOX_WORKER_DATABASE_URL` in the Arq worker's process environment. When using the
combined Render `api.run_services` supervisor, configure the variable on the supervisor;
it forwards it only to Arq and strips it from the Uvicorn API child. With separate
services, configure it only on the Arq worker service:

- `OUTBOX_WORKER_LOGIN_ROLE=gilani_outbox_login`
- `OUTBOX_WORKER_DATABASE_URL=<secret connection URL whose username is gilani_outbox_login>`

The role must exist before migration `0041_worker_login_isolation` runs, and
`OUTBOX_WORKER_LOGIN_ROLE` must be set when that migration executes. If the
migration has already run without the setting, provision the login and have a
database administrator grant the two worker roles explicitly:

```sql
GRANT gilani_outbox_worker TO gilani_outbox_login;
GRANT gilani_account_deletion_worker TO gilani_outbox_login;
```

Only grant these memberships to the dedicated worker login. Never grant them
to `gilani_runtime`, the API connection login, or a shared administrative
login. The migration fails in staging/production if the setting is missing.
In test/development, omitting it revokes all existing worker-role memberships
and grants no replacement, leaving outbox processing safely disabled until
the dedicated login is provisioned and the memberships are granted.

## Account deletion event integrity

Every `account.deletion.execute` event for an account that is not already
deleted must reference a durable row in `identity.account_deletion_requests`.
An event without its matching request is treated as an integrity failure and
scheduled for retry; it is not allowed to initiate erasure. A duplicate event
for an already-deleted account can be safely acknowledged without repeating
provider cleanup.

## RLS and session settings

`app.service_context` is not an authorization credential. It may still be
used by unrelated legacy workflows, but account-deletion and outbox worker RLS
policies rely on PostgreSQL role membership. A session setting cannot grant a
role membership or satisfy the worker-role policies.

The status-token lookup is exposed through a narrowly scoped
`SECURITY DEFINER` function. Keep its fixed search path and restricted
`EXECUTE` grant; do not grant direct worker or table privileges to anonymous
callers.

Migration downgrade restores the previous policy definitions, including the
legacy GUC-based behavior, and refuses to drop
`identity.account_deletion_requests` while request history remains. Archive
that history and explicitly review the security implications before any
downgrade; do not treat rollback as a way to erase deletion audit history.

## Verification

Run the PostgreSQL-backed API integration suite after migrations:

```bash
cd apps/api
uv run --locked alembic upgrade head
uv run --locked pytest src/tests/integration/test_account_deletion_lifecycle.py -q --tb=short
uv run --locked pytest src/tests/integration -q --tb=short
```

The integration database must include the `gilani_runtime` role. The CI
integration connection should be a database administrator only for test setup;
the test explicitly changes session authorization to `gilani_runtime` to
prove that the runtime login cannot assume the worker role.

Do not apply migrations or test destructive deletion workflows against a
production or staging database. Use disposable PostgreSQL data and synthetic
accounts.
