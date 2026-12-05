# GilaniAI API — Security Architecture & Proposed Implementations

**Version:** 1.0.0
**Target Scope:** `apps/api` (FastAPI backend service)
**Regulatory Context:** Kenya Data Protection Act (DPA 2019), GDPR, COPPA principles for student privacy

---

## 1. Executive Summary & Security Principles

GilaniAI processes educational data, student learning interactions, parental payments, and performance analytics for Kenyan students. The security model prioritizes:

1. **Tenant Isolation**: Student and teacher records are strictly isolated via Row-Level Security (RLS) and repository-level predicate checks.
2. **Zero Password Footprint**: Full passwordless design reduces credential stuffing, dictionary attacks, and exposure from third-party leaks.
3. **Defense in Depth**: Security controls apply at edge routing, rate limiting, token verification, application authorization, and database layer.
4. **Audit Immutability**: Critical security, privilege modifications, and data access events are logged to append-only audit tables.

---

## 2. Threat Modeling & Attack Surfaces

| Attack Vector                        | Target Subsystem                             | Severity | Implemented / Proposed Mitigations                                                                |
| :----------------------------------- | :------------------------------------------- | :------- | :------------------------------------------------------------------------------------------------ |
| **Token Hijacking & Replay**         | Auth / Bearer JWT                            | High     | Asymmetric/HMAC verification, expiration checks, token jti blacklisting in Redis upon logout.     |
| **Prompt Injection / Jailbreaks**    | AI Streaming (`/v1/chat`)                    | High     | System prompt sandboxing, pre-flight input sanitization, curriculum-grounded guardrails.          |
| **Denial of Service (DoS)**          | All Endpoints / AI Gateway                   | High     | Redis sliding window rate limits, per-tenant bulkheads, timeout policies, IP throttling.          |
| **BOLA / IDOR**                      | Threads, Notes, Quizzes                      | Critical | Database RLS session policies + SQLAlchemy user_id query predicates.                              |
| **Payment Spoofing**                 | M-Pesa Callback (`/payments/mpesa/callback`) | Critical | IP allowlisting (Safaricom Daraja CIDRs), transaction hash validation, idempotent reconciliation. |
| **Unauthorized Escalation**          | Admin API (`/v1/admin/*`)                    | Critical | Dual-layer RoleGuards, token claim re-verification, self-demotion prevention checks.              |
| **PII Data Leakage (Minor Privacy)** | Logging, Sentry, Analytics                   | High     | Redaction of emails, phone numbers, and chat prompts from log streams.                            |

---

## 3. Implemented Security Controls

### 3.1 Authentication & Token Verification

- Handled by [`api.auth.token_verifier.TokenVerifier`](file:///home/elly/projects/gilani/apps/api/src/api/auth/token_verifier.py).
- Validates signature, audience (`authenticated`), expiration (`exp`), and issuer claims.
- Decodes principal attributes into an immutable `AuthenticatedPrincipal` dataclass.

### 3.2 Authorization & RBAC

- Role guards ([`api.auth.guards`](file:///home/elly/projects/gilani/apps/api/src/api/auth/guards.py)) inspect active role tuples (`student`, `teacher`, `admin`).
- Endpoints declare strict dependencies:

  ```python
  @router.get("/admin/users", dependencies=[Depends(require_admin)])
  async def list_users(...):
      ...
  ```

- Superadmin safeguard prevents an administrator from revoking their own admin privileges:

  ```python
  if target_user_id == principal.user_id and "admin" not in new_roles:
      raise ForbiddenError("Admin cannot self-revoke admin privileges.")
  ```

### 3.3 Cron & Webhook Signatures

- Scheduled endpoints (e.g. `/v1/notifications/digest`) require timing-safe HMAC secret comparison:

  ```python
  if not hmac.compare_digest(provided_secret, config.cron_secret):
      raise ForbiddenError("Invalid cron secret header.")
  ```

- Outgoing webhooks to Zapier/CRM include an `X-Gilani-Signature` header computed via HMAC-SHA256.

### 3.4 Rate Limiting & Abuse Prevention

- Redis-backed sliding window limiter aligned with East Africa Time (EAT / UTC+3) midnight reset.
- Tiered quotas distinguish `Free` tier (e.g. 10 messages/day) from `Pro` tier (unlimited/boosted).
- Atomic Lua scripts prevent race conditions during concurrent burst requests.

---

## 4. Proposed Security Implementations (Roadmap)

To elevate GilaniAI to enterprise-grade educational compliance, the following implementations are scheduled:

### 4.1 mTLS & IP Allowlisting for Daraja M-Pesa Webhooks

- **Objective**: Prevent spoofed payment callback deliveries.
- **Implementation**:
  - Configure reverse-proxy (Nginx / Cloudflare / Envoy) to allow only Safaricom's published IP blocks:
    - Production: `196.201.214.200/29`, `196.201.213.114/32`, `196.201.214.206/32`, `196.201.214.207/32`.
  - Validate the `TransactionType` and query Daraja's transaction status API before settling tokens if callback origin is uncertain.

### 4.2 End-to-End PII Redaction in Logs

- **Objective**: Ensure child privacy compliance (Kenya DPA 2019 Section 30).
- **Implementation**:
  - Install a custom log filter in [`api.core.logging`](file:///home/elly/projects/gilani/apps/api/src/api/core/logging.py) targeting patterns:
    - Kenyan phone formats: `(\+?254|0)[17]\d{8}`
    - Email addresses: `[\w\.-]+@[\w\.-]+\.\w+`
    - Student chat questions containing names or school identification.

### 4.3 Webhook Idempotency Store in Redis

- **Objective**: Ensure Daraja and third-party webhooks can never be double-processed under network retries.
- **Implementation**:
  - Store `mpesa:txn:{TransactionID}` in Redis with 7-day TTL before executing ledger writes.
  - Reject duplicate requests with HTTP `200 OK` (to acknowledge Daraja) while skipping internal balance increments.

### 4.4 Automated Secret Rotation & KMS Integration

- **Objective**: Protect database passwords, Daraja API credentials, and JWT signing keys.
- **Implementation**:
  - Integrate AWS KMS or HashiCorp Vault.
  - Dynamically inject credentials at runtime rather than relying on persistent local environment variables.

### 4.5 AI Content Safety & Red Teaming Pipeline

- **Objective**: Prevent students from generating harmful content, self-harm discussions, or academic cheating bypasses.
- **Implementation**:
  - Implement a dual-stage safety filter using Gemini's native safety settings (`HARM_CATEGORY_DANGEROUS_CONTENT`, `HARM_CATEGORY_HARASSMENT`).
  - Automatically route mental health queries or distress keywords to verified national hotlines (e.g., Childline Kenya 116).

---

## 5. Security Incident Response & Reporting

If a vulnerability or security event is discovered:

1. Immediately contact the security team: `security@gilaniai.site`.
2. Do not disclose the issue publicly until a patch has been validated and deployed.
3. Access logs and audit events are preserved under `audit.audit_logs` for forensic review.
