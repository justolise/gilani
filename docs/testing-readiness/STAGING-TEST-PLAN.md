# GilaniAI — Staging Test Plan

Execute all checks against the isolated staging environment only (never production):

1. **Health & Readiness**: `GET /healthz` and `GET /readyz` return `200 OK`.
2. **Authentication & Role Preservation**: Email OTP, Google OAuth, token refresh, expired/revoked token rejection (`401`), and existing role preservation on re-login.
3. **Student Journey**: Onboarding, AI tutor streaming, note upload & full note view, quiz generation/submission, study planner, quota display, and collapsible RAG citations.
4. **Teacher Journey**: Independent and school-affiliated onboarding, admin approval, assignment/school-scoped learner access, escalation response, and verification that unrelated learners return `403`/`404`.
5. **Admin Journey**: Role management, user suspension, AI model/price versioning, routing policies, and audit log verification.
6. **Payments & Wallet Concurrency**: M-Pesa sandbox checkout snapshot, callback authentication, replay idempotency, and wallet balance == sum of `wallet_ledger_entries`.
7. **Account Deletion & Outbox**: OTP confirmation creates both `identity.account_deletion_requests` and `commerce.outbox_events`, `X-Deletion-Status-Token` polling works, worker completes erasure with `gilani_account_deletion_worker`, and financial audit rows are preserved.
8. **Automated Workflow**: Run `.github/workflows/staging-role-acceptance.yml` via `workflow_dispatch`.
