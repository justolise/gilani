# GilaniAI Staging Acceptance Runbook

## Purpose

This runbook defines the controlled staging checks required before a production release involving learner, teacher, administrator, account-privacy, AI-credit or M-Pesa workflows.

A passing GitHub Actions run proves that the tested code and automated test environments pass. It does not replace acceptance against the deployed staging API, database, Redis, storage, email/SMS and payment-provider sandbox.

## Safety rules

- Use a dedicated staging deployment, database, Redis namespace, storage bucket and provider credentials.
- Use synthetic accounts and synthetic learning content only. Never copy production learner records into staging.
- Do not use production Supabase service-role keys, database URLs, M-Pesa credentials, AI keys or notification credentials in staging.
- Store secrets in the protected GitHub environment or hosting secret manager. Never commit them or paste them into issues, PR comments or chat.
- Keep customer AI billing, model routing and payment activation disabled unless the specific staging test requires them and the test is explicitly approved.
- Use only Safaricom Daraja sandbox transactions for payment acceptance.
- Do not run destructive deletion tests against real accounts or shared staging accounts.
- Record request IDs, synthetic account IDs, timestamps and pass/fail evidence. Do not record passwords, OTPs, bearer tokens, payment secrets or learner content.

## Environment readiness gate

Before running journeys, the release owner verifies:

- [ ] Staging web, API and callback URLs use HTTPS and the intended staging domains.
- [ ] Staging API points to a non-production database and non-production Redis.
- [ ] Staging storage is isolated from production storage.
- [ ] Auth issuer/audience and callback allowlists match the staging project.
- [ ] Email/SMS delivery is sandboxed or restricted to approved test recipients.
- [ ] AI provider credentials and quotas are staging-specific and spending limits are bounded.
- [ ] M-Pesa Daraja sandbox credentials and callback URL are configured as protected secrets.
- [ ] Database migrations have completed and readiness checks pass.
- [ ] Background workers and scheduled jobs are running.
- [ ] The dedicated outbox worker login is provisioned; `OUTBOX_WORKER_LOGIN_ROLE` is set for the migration runner and worker process; `OUTBOX_WORKER_DATABASE_URL` reaches only the Arq process (the combined Render supervisor strips it from Uvicorn).
- [ ] Admin alert delivery is configured to a designated test recipient.
- [ ] Backups, restore point and rollback owner are documented.
- [ ] No production secrets or production data are present in staging.

Do not mark this gate passed if any item is unknown. Record the blocker and owner.

## Automation readiness

The staging smoke scripts and the protected manual GitHub Actions workflow are repository components in PR #247. The workflow is `.github/workflows/staging-role-acceptance.yml`. Before dispatching an automated journey, verify that the exact candidate branch contains the scripts and workflow and that the candidate SHA is the one intended for staging. The workflow file does not provision staging services or credentials.

Configure the protected workflow on the candidate branch:

- Configure the GitHub environment named `staging`.
- Set `GILANI_STAGING_API_ORIGIN`, `GILANI_STAGING_ALLOWED_ORIGIN` and `GILANI_STAGING_STUDENT_EMAIL` as environment variables.
- Set `GILANI_STAGING_STUDENT_TOKEN`, `GILANI_STAGING_TEACHER_TOKEN` and `GILANI_STAGING_ADMIN_TOKEN` as environment secrets.
- Require an authorized reviewer through environment protection rules.
- Dispatch only with the explicit `STAGING` confirmation.
- Confirm the workflow candidate SHA matches the intended release candidate.
- Never expose tokens in logs, job summaries, artifacts or issue comments.

A workflow file being present or CI-valid does not mean the staging environment has been configured or that a live staging journey has passed.

## Synthetic account set

Create fresh, clearly labelled synthetic accounts for each acceptance cycle:

| Account | Required characteristics |
|---|---|
| Student A | Active learner with own conversations, notes, quiz attempts and AI usage |
| Student B | Separate learner used to verify cross-account isolation |
| Independent Teacher | Teacher not affiliated with a school |
| School Teacher | Teacher linked to a test school/organisation and permitted scope |
| School Admin | Administrator for the test school/organisation, if supported by the configured role model |
| Platform Admin | Active platform administrator with administrative audit access |

Use unique synthetic email addresses and phone numbers. Do not reuse personal accounts. Keep owner OTP access with the test operator.

## Acceptance journeys

### A. Authentication, onboarding and role isolation

- [ ] Student signup and onboarding complete; student lands on learner experience.
- [ ] Independent teacher onboarding completes without requiring school affiliation.
- [ ] School-affiliated teacher onboarding completes with the expected school verification/approval state.
- [ ] Unverified or pending teacher cannot access restricted teacher capabilities.
- [ ] Teacher settings, navigation and profile do not expose learner-only tutor preferences or learner curriculum controls.
- [ ] Admin navigation and settings do not expose learner tutor preferences.
- [ ] Role changes require authorized server-side action and produce audit records.
- [ ] Client-supplied role or user ID cannot grant access.

### B. Student learning and data isolation

- [ ] Student can create and reopen a conversation, note, quiz attempt and study plan.
- [ ] AI output rendering works on web and Android, including mathematics and long expressions.
- [ ] Student A cannot read, update, export or delete Student B's private records.
- [ ] Teacher access is limited to an explicitly assigned learner or permitted school scope.
- [ ] Teacher cannot browse unrelated learner conversations, messages, notes or private usage.
- [ ] Admin access is limited to the documented administrative purpose and audited where required.

### C. Teacher and administrator workflows

- [ ] Teacher can view only learners and escalations within the permitted assignment/school scope.
- [ ] Teacher can review and resolve an eligible escalation.
- [ ] Duplicate open escalation creation is rejected.
- [ ] School affiliation and verification states are visible to the appropriate administrator.
- [ ] Admin role-management actions are authorized and audited.
- [ ] Admin can inspect billing and operational status without exposing unnecessary learner content.
- [ ] Admin deletion-job queue inspection and retry actions enforce the active admin role and audit reason.

### D. AI billing and usage

Keep the staging billing activation state explicit and recorded before this journey.

- [ ] The displayed chat estimate is the server reservation, not a promised final charge.
- [ ] Reservation is created before provider execution and respects configured operation limits.
- [ ] Successful operations settle from measured provider usage and captured price versions.
- [ ] Failed operations follow the defined release/review rules; ambiguous provider usage is not silently refunded.
- [ ] Monthly learner cap includes the intended settled spend and outstanding reservations.
- [ ] Cap exhaustion prevents new chargeable operations and returns a stable user-facing response.
- [ ] Usage history and monthly cap status are scoped to the authenticated learner.
- [ ] Fallback provider attempts and partial streams retain usage attribution.
- [ ] Unpriced provider usage moves to review and triggers the operational alert path.
- [ ] Imported provider invoice variance and incomplete-usage alerts are delivered to the designated staging administrator.
- [ ] No alert contains learner identity, prompts or learning content.
- [ ] No provider invoice import or alert automatically changes customer prices, balances or credits.

### E. M-Pesa sandbox

Run only after the Daraja sandbox configuration has been verified.

- [ ] Initiate an STK Push using a sandbox test number and server-owned price.
- [ ] Confirm pending payment is persisted with immutable checkout price snapshot.
- [ ] Process a valid successful callback and verify one atomic payment/plan or credit fulfilment.
- [ ] Replay the same callback and verify no duplicate credit or plan activation.
- [ ] Process a failed/cancelled callback and verify no credit is granted.
- [ ] Test malformed, mismatched and unknown checkout identifiers.
- [ ] Test callback retry after a transient database failure.
- [ ] Verify receipt delivery is asynchronous and does not reverse completed payment.
- [ ] Reconcile a provider-confirmed payment that has not yet been credited using the audited idempotent path.
- [ ] Confirm no staging transaction appears in production records.

### F. Account export and deletion

Use a disposable synthetic student account with known synthetic records.

- [ ] Authenticated owner can request an export.
- [ ] Export contains the account's eligible records and excludes another learner's data.
- [ ] One-time download token expires and cannot be replayed.
- [ ] Token is not written to access logs or application logs.
- [ ] Owner initiates deletion and completes the required OTP confirmation.
- [ ] Deletion status remains available using the intended short-lived status credential after normal identity revocation.
- [ ] Worker removes or anonymises application data according to the currently approved policy.
- [ ] Associated storage objects and orphaned account-prefix uploads are cleaned up.
- [ ] Provider failure leaves a retryable job; a subsequent retry completes safely.
- [ ] Duplicate deletion events do not cause duplicate destructive work or duplicate alerts.
- [ ] Required financial and audit records remain preserved according to the approved policy.
- [ ] Stalled-job alert is delivered without learner identity or account payload.
- [ ] No legal-hold or retention-protected record is erased unless the approved policy permits it.

The current deletion implementation has documented technical retention behaviour, but the retention periods and legal-hold policy still require approval. Do not mark legal deletion acceptance complete until those decisions are approved and any required hold controls are implemented and tested. Synthetic technical deletion tests may proceed only within the currently documented behaviour and with disposable accounts.

### G. Observability and recovery

- [ ] API health and readiness endpoints expose no secrets or internal connection details.
- [ ] Logs carry request/correlation IDs and redact tokens, credentials and sensitive query parameters.
- [ ] Failed background jobs are visible with safe error categories and bounded retry behaviour.
- [ ] Admin alerts are delivered for the configured critical failure cases.
- [ ] Restore procedure is rehearsed against an isolated staging restore target.
- [ ] Rollback steps and responsible owner are recorded.
- [ ] After rollback rehearsal, verify payment, ledger, account and outbox consistency.

## Evidence record

For each acceptance cycle, record:

- Release commit SHA and PR numbers.
- Staging web/API build identifiers.
- Database migration revision.
- Date/time and operator.
- Synthetic account labels (not passwords or OTPs).
- Journey/test case, result and evidence link.
- Request/correlation IDs for failures.
- Defect/incident reference and retest result.
- Final acceptance decision and approver.

## Exit criteria

Staging acceptance is complete only when:

1. Every applicable journey above passes, or an explicitly approved exception is documented with an owner and expiry.
2. No unresolved critical/high security or data-isolation defect remains.
3. Payment idempotency, wallet ledger integrity and reconciliation checks pass.
4. Account export/deletion and retry behaviour pass with synthetic data.
5. Web and Android parity checks pass for the covered learner and teacher journeys.
6. Restore and rollback rehearsal pass.
7. External approvals required by the privacy and financial policies are recorded.

A green CI pipeline alone is not a staging acceptance sign-off.
