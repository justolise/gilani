# GilaniAI Platform Security Architecture & Controls (SECURITY.md)

**Classification:** Internal Engineering Standard
**Document Owner:** Principal Application Security Engineer
**Scope:** GilaniAI Monorepo (`apps/api`, `apps/web`, `apps/site`, `packages/*`, and legacy server routes)
**Compliance Baseline:** Kenya Data Protection Act (DPA 2019), GDPR Principles for Minor/Student Privacy, OWASP Top 10 API Security (2023)

---

## 1. Security Philosophy & Principles

GilaniAI is Kenya's localized AI study tutor for secondary education (CBC & 8-4-4). The platform operates under zero-trust assumptions:

1. **Backend Owns All Security Decisions**: The client (React web, Astro site, Capacitor mobile) is untrusted presentation logic. All authentication, authorization, quotas, rate limits, and database operations are strictly enforced at the FastAPI backend boundary.
2. **Strict Multi-Tenant Isolation**: No student may read or mutate another student's conversations, messages, notes, quiz attempts, study plans, or financial records. This is enforced via double-gate authorization (FastAPI route dependencies + PostgreSQL Row-Level Security).
3. **Zero Raw Password Storage**: Authentication is 100% passwordless via ephemeral 6-digit verification codes (OTP) hashed with SHA-256 and expiring within 10 minutes.
4. **Defense in Depth**: Security controls apply hierarchically: Network $\to$ Reverse Proxy $\to$ Gateway Rate Limiting $\to$ JWT Signature Verification $\to$ Role Guards $\to$ Service Layer $\to$ Row-Level Security (RLS) $\to$ Database Schema Isolation.
5. **Auditing of Privileged Operations**: Every role modification, account deletion, administrative review, and financial state change produces an immutable audit trail in `audit.audit_logs`.

---

## 2. Authentication & Identity Lifecycle

### 2.1 Identity Provider & Token Verification

- Primary identity integration is managed via Supabase Auth / provider-neutral JWT standards implemented in [`apps/api/src/api/auth/token_verifier.py`](file:///home/elly/projects/gilani/apps/api/src/api/auth/token_verifier.py).
- **Mandatory Token Checks**:
  1. **Signature & Algorithm**: Rejects unsigned, forged, or algorithm-substituted (`none`, symmetric-asymmetric confusion) tokens.
  2. **Audience & Issuer**: Requires `aud == "authenticated"` and verifies the issuer domain.
  3. **Expiration**: Rejects expired tokens with explicit 401 Unauthorized errors.
  4. **Subject Mapping**: Resolves subject UUID into an immutable `AuthenticatedPrincipal(user_id, email, roles, status)`.

### 2.2 Passwordless OTP & Account Protection

- Otp delivery channels: User-selected transactional Email or Africa's Talking SMS.
- OTPs are stored exclusively as `hashlib.sha256(otp.encode()).hexdigest()` with max-age 600s.
- Account deletion requires an OTP re-authentication handshake prior to triggering irrevocable data erasure.

---

## 3. Authorization & Access Control Matrix

### 3.1 Role Hierarchy & Endpoint Guards

The system defines 3 canonical roles:

- `student`: Standard access to their own study materials, chat sessions, quizzes, and subscriptions.
- `teacher`: Educational access to review assigned student escalations, submit guidance notes, and resolve queries.
- `admin`: Platform administrative oversight, user management, role elevation, stuck-payment inspection, and audit inspection.

Enforced via declarative guards in [`apps/api/src/api/auth/guards.py`](file:///home/elly/projects/gilani/apps/api/src/api/auth/guards.py):

```python
@router.get("/admin/users", dependencies=[Depends(require_admin)])
async def list_users(...): ...
```

### 3.2 Superadmin Protection

Administrators cannot self-demote or revoke their own administrative privileges, preventing accidental lockout or orphaned privilege states.

---

## 4. Database Security & 8-Schema Partitioning

The PostgreSQL database enforces tenant isolation using 8 domain schemas and Row-Level Security:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        PostgreSQL 16 Database                          │
│  identity       - users, user_profiles, user_roles, user_settings      │
│  learning       - conversations, messages, feedback, escalations       │
│  knowledge      - documents, document_chunks (pgvector 768-dim)        │
│  commerce       - subscriptions, payments, payment_ledger, outbox_events│
│  communications - contact_messages, newsletter_subscribers             │
│  analytics      - daily_usage_rollups, rate_limit_counters             │
│  audit          - audit_logs (append-only)                             │
│  public         - alembic_version                                      │
└────────────────────────────────────────────────────────────────────────┘
```

### 4.1 RLS Enforcement via Session Context

Upon acquiring a database connection from the pool, the session context variable `app.current_user_id` is set to the authenticated principal's UUID.

```sql
ALTER TABLE learning.conversations ENABLE ROW LEVEL SECURITY;
CREATE POLICY conversations_owner_isolation ON learning.conversations
    FOR ALL
    USING (user_id = NULLIF(current_setting('app.current_user_id', true), '')::uuid);
```

---

## 5. AI Safety & Grounding Controls

1. **Pre-Streaming Verification**:
   Before a single token is emitted across the SSE stream, the AI gateway validates prompts against safety rules, checks daily rate quotas in Redis, and enriches context using authorized note chunks retrieved via cosine similarity `<->`.
2. **Provider Failover**:
   Resilient provider chain: Google Gemini $\to$ Groq (Llama 3 70B) $\to$ Anthropic Claude $\to$ OpenAI GPT-4o.
3. **No Autonomous Financial or Privilege Power**:
   AI responses are strictly presentation data and can never authorize wallet credits, role assignments, or database writes outside approved learning session state.

---

## 6. Financial & M-Pesa Security

1. **Server-Owned Pricing**: All plan costs (Free KES 0, Pro KES 500/month) are server-authoritative constants. Clients cannot supply price or currency.
2. **Phone Number Sanitization**: Strict regex validation (`^(?:254|\+254|0)?([17]\d{8})$`) normalizes Kenyan phone numbers to E.164 (`254XXXXXXXXX`).
3. **Idempotent Callbacks**: The Daraja webhook callback handler checks existing transactions in `commerce.payment_ledger` to prevent duplicate token credits or double-activations.
4. **Outbox Pattern**: Payment completions atomically write events to `commerce.outbox_events` ensuring at-least-once asynchronous receipt delivery without distributed locking.

---

## 7. Operational Secrets & Vulnerability Management

1. **Secret Segregation**: No production secrets or API keys are stored in code. `.env.example` contains variable names only.
2. **Zero Client Leakage**: Sensitive credentials (`SUPABASE_JWT_SECRET`, `GEMINI_API_KEY`, `MPESA_PASSKEY`, `CRON_SECRET`) are never prefixed with `VITE_` or exposed to frontend bundles.
3. **Automated Vulnerability Checks**: All pull requests run locked dependency checks (`uv lock --check`, `pnpm install --frozen-lockfile`) and security linters.
