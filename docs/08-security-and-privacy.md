# GilaniAI Security and Privacy Requirements

## 1. Security principles

- Deny by default.
- Authenticate every protected API request.
- Authorize every resource operation server-side.
- Use RLS as defense-in-depth, not as the only authorization layer.
- Never trust client-supplied user IDs, roles, plans, prices or payment status.
- Keep secrets server-side.
- Use parameterized SQL and validated input.
- Log security events without logging secrets or unnecessary student content.

## 2. Authentication

Retain Supabase Auth in Option A.

- Verify JWT signature, issuer, audience, expiry and subject.
- Determine actual project signing algorithm and key rotation configuration.
- Prefer JWKS-based verification for asymmetric signing; if the project uses symmetric signing, store secret only server-side and define rotation.
- Do not treat decoding without signature verification as authentication.
- Keep Auth admin operations server-side.
- Service-role key must never be exposed in browser variables or logs.

## 3. Authorization and database

- API role checks are authoritative.
- Role changes require admin permission and audit.
- RLS is enabled on sensitive tables.
- Runtime DB role has no superuser/BYPASSRLS.
- Separate runtime and migration credentials.
- `app.user_id` is transaction-local and set only from verified JWT.
- Ensure SQLAlchemy session/transaction context cannot leak between pooled requests.
- Test tenant/user isolation with two users and reused connections.
- Security-definer functions use fixed `search_path` and least privilege.

## 4. Payment security

- Verify callback secret/signature with constant-time comparison.
- Validate callback payload.
- Verify Safaricom transaction status in production.
- Use unique checkout identifiers and idempotency constraints.
- Apply payment, plan and wallet changes atomically.
- Keep append-only ledger and reconciliation trail.
- Never let browser mark payment successful.
- Do not log callback secrets in URL/access logs; plan a safer signature approach.

## 5. Upload and AI safety

- Enforce upload size and MIME/extension checks on client and server.
- Validate actual file content; do not rely only on filename.
- Malware scan where available and risk-appropriate.
- Use safe parsers with resource limits.
- Treat uploaded/retrieved content as untrusted instructions.
- Keep system prompts private.
- Enforce model allowlists, timeouts and token budgets.
- Avoid logging full prompts containing student personal information.

## 6. Privacy and minors

GilaniAI serves secondary-school learners, many of whom may be minors.

- Collect only data needed for learning and service operation.
- Document purpose, legal basis, retention and deletion for each data category.
- Review guardian/school consent requirements where applicable.
- Provide clear privacy notice and rights-request workflow.
- Restrict teacher access to legitimate educational scope.
- Avoid exposing private chat history in broad admin/teacher listings unless necessary and authorized.
- Define retention for messages, uploaded documents, embeddings, logs and payment records.
- Support access, correction, deletion and export processes as legally required.
- Review obligations under Kenya's Data Protection Act 2019 and ODPC requirements with qualified counsel. This document is not legal advice.

## 7. Account export, deletion and retention

- `GET /v1/settings/export` returns the authenticated user's account, learning, notes, teacher/school relationship, notification, analytics, audit and financial records as JSON.
- `GET /v1/settings/export/archive` returns the same JSON data plus original private note uploads, chat attachments, and original files uploaded by the account to shared learning resources. The ZIP includes `files/manifest.json`; attachments are capped at 100 MiB in total.
- Both export formats use `Cache-Control: no-store, private` and create an `account.data_exported` audit record containing the format, actor and subject. Exported credentials, one-time tokens and vector embeddings are excluded.
- Self-service deletion requires an email OTP stored in Redis. Requests have a resend cooldown, a short expiry, a five-attempt limit, and atomic single-use verification. The flow fails closed if Redis is unavailable.
- Administrators can initiate assisted deletion through `POST /v1/admin/account-lifecycle/users/{user_id}/request-deletion`, supplying a mandatory reason. The reason, initiating administrator and target are audited. The account owner receives a one-time code and must sign in and confirm it; administrator initiation alone does not erase data.
- Administrator accounts are excluded from this workflow and require a separately governed process.
- The deletion workflow removes the linked Supabase Auth identity, revokes application sessions, disables the local account, erases user-owned learning/profile data and private note/chat attachment objects, and scrubs user-linked queued email payloads.
- Financial records and wallet/ledger references are retained under the stable internal account ID for reconciliation. Direct account email and payment phone fields are cleared; immutable audit records are retained.
- Guardian-consent evidence is retained with guardian identifiers removed and its one-time token invalidated. Shared schools and published learning resources are retained; creator/contact references are anonymized where they identify the deleted account.
- Account deletion first verifies the email OTP, then commits a durable outbox job and disables the account in a dedicated transaction-local RLS service context. The background worker retries Auth and storage cleanup with bounded backoff until final database cleanup commits; deletion jobs are not dead-lettered after a fixed attempt count. Ordinary requests retain their normal owner/admin RLS policies.
- Retention periods for financial, audit and guardian-consent evidence still require documented approval under the applicable Kenyan legal and regulatory requirements. This implementation does not itself establish those retention periods or constitute legal advice.

## 8. Secrets and environment variables

- `.env.example` contains names only.
- Production secrets live in hosting secret manager.
- Rotate Supabase service-role, DB, AI, M-Pesa, email, SMS, push and webhook secrets if exposed.
- Never commit `.env`, `.env.production`, Supabase local `.temp` metadata or credential dumps.
- Only `VITE_`/public-prefixed values reach browser bundles.
- Use separate secrets for local, staging and production.

## 9. Audit and incident response

Audit:

- role changes;
- payment state/credit changes;
- admin settings;
- account deletion;
- sensitive exports;
- escalation assignment and resolution.

Incident procedures must cover:

- leaked key;
- unauthorized access;
- suspected cross-user data exposure;
- payment mismatch/duplicate credit;
- data loss/corruption;
- Auth outage;
- database outage.

Preserve evidence, contain access, rotate credentials, assess affected data and follow applicable notification obligations.
