# GilaniAI — Known Limitations & Pre-Staging Blockers

1. **Local Docker / PostgreSQL Unavailable in Current Container**: PostgreSQL integration tests (`test_payment_fulfilment.py`, `test_account_deletion_lifecycle.py`) could not be executed locally against a live Postgres container in this workspace; they must be verified by CI (`PostgreSQL & pgvector Migration Validation`) and against isolated staging Postgres.
2. **Pre-existing Local `solveSymbolicMath` Test**: `test_symbolic_tool_solves_supported_polynomial` in `src/tests/test_tutor_tools_security.py` fails locally when `sympy` is not matched to the expected key, though CI Python validation passed.
3. **External Staging Infrastructure**: Isolated staging PostgreSQL, Redis, Supabase project, and HTTPS hostnames (`api-staging.gilaniai.site`, `app-staging.gilaniai.site`) are not yet provisioned by an operator.
4. **AI Billing Feature Flags**: `AI_BILLING_ENABLED` and `AI_MODEL_ROUTING_ENABLED` remain `false` by default until model catalog rows, price versions, and plan entitlements are seeded in staging.
