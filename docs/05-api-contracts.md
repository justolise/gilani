# GilaniAI API Contract and Service Boundaries

## 1. API conventions

- Base path: `/v1`.
- JSON request/response unless streaming or binary upload.
- Bearer token: `Authorization: Bearer <Supabase access token>`.
- UUIDs are serialized as strings.
- Timestamps are ISO-8601 UTC.
- Pagination is cursor- or offset-based consistently per endpoint; document limits.
- Validate all inputs with Pydantic.
- Return consistent error shape:

```json
{
  "error": {
    "code": "RESOURCE_NOT_FOUND",
    "message": "The requested resource was not found.",
    "request_id": "..."
  }
}
```

- Do not leak stack traces, SQL errors, provider credentials or internal prompts.
- Generate OpenAPI from FastAPI and generate TypeScript types from that schema.

## 2. Authentication

- Public: health/liveness, public content and explicitly public endpoints.
- Protected: all learner, teacher and admin data.
- Admin/teacher authorization comes from application database roles.
- JWT verification must validate signature, issuer, audience, expiry and subject.
- Confirm current Supabase signing algorithm and key-rotation method before choosing static secret versus JWKS verification.

## 3. Endpoint domains

The PDF's proposed endpoints are a starting point, not a complete verified route inventory. The current app has TanStack server functions and API routes that must be enumerated before freezing the final API contract.

Proposed domains:

| Domain             | Proposed routes                                             | Access                                |
| ------------------ | ----------------------------------------------------------- | ------------------------------------- |
| Health             | `GET /healthz`, `GET /readyz`                               | Public/internal                       |
| Identity           | `GET /v1/me`, `PATCH /v1/me`                                | User                                  |
| Account            | deletion request/confirm                                    | User                                  |
| Threads            | `GET/POST /v1/threads`, `GET/PATCH/DELETE /v1/threads/{id}` | Owner                                 |
| Chat               | `POST /v1/chat`, retry route                                | Owner                                 |
| Notes              | create, chunk/process, finalize, retry, delete              | Owner                                 |
| Quizzes            | generate, list, attempt, result                             | Owner                                 |
| Planner            | generate, list, update items                                | Owner                                 |
| Escalations        | create, list, assign, review, resolve                       | Owner/teacher/admin                   |
| Feedback           | submit/list                                                 | User/admin                            |
| Uploads            | upload, status, download/delete                             | Owner                                 |
| Billing            | initiate STK, payment status, history                       | User                                  |
| M-Pesa             | callback                                                    | Signed/shared-secret provider request |
| Notifications      | list, read, delete, preferences                             | User                                  |
| Admin              | users, roles, feedback, messages, rate limits, payments     | Admin                                 |
| Contact/newsletter | submit/subscribe/admin review                               | Public/admin                          |

## 4. Chat streaming contract

The current frontend uses Vercel AI SDK `DefaultChatTransport`. Preferred target is to emit the AI SDK UI message stream protocol directly from FastAPI:

- `Content-Type: text/event-stream`
- `x-vercel-ai-ui-message-stream: v1`
- correct framing and terminal event semantics
- line-level flush behavior
- no buffering of the entire answer
- clear error event
- persist assistant output and usage after completion
- persist partial output with explicit incomplete status on disconnect

If the FastAPI implementation cannot preserve protocol compatibility immediately, retain a temporary TypeScript streaming bridge while the API owns all other business operations. The bridge must be temporary, documented and covered by contract tests.

## 5. Idempotency

Require idempotency keys for operations that may be retried and create financial or durable effects:

- M-Pesa initiation;
- payment callback processing;
- token credit;
- plan activation;
- note chunk processing;
- outbox delivery;
- potentially chat turn creation.

For M-Pesa specifically:

- `POST /v1/payments/mpesa/initiate` requires a client-generated UUID `idempotency_key`.
- The client must reuse that key when retrying the same checkout attempt; a changed amount or plan must use a new key only after the previous attempt is known to have failed.
- Persist the payment intent, amount, plan and normalized payer phone before sending the STK Push.
- If the Daraja request times out or its outcome is ambiguous, retain the intent as `initiation_unknown`; never automatically send another STK Push for that key.
- A retry for an unresolved key returns the existing payment ID so the client can check its status without initiating another charge.
- Fulfil only after the callback amount, payer phone and receipt are validated and Daraja independently confirms the checkout.
- Claim fulfilment with one atomic database insert protected by the unique payment ID constraint; commit the marker and financial side effects in the same transaction.

Use unique constraints as the final protection. Application pre-checks alone do not prevent races.

## 6. Health checks

- `/healthz`: process is alive; no expensive dependency calls.
- `/readyz`: verifies required dependencies (database and Redis) with bounded timeouts.
- Never return secrets, internal hostnames or raw connection errors.
- Separate Auth-provider availability from database liveness in metrics.

## 7. OpenAPI contract lifecycle

- FastAPI schema is the API source of truth.
- Generate TS declarations in CI.
- Fail CI if generated types are stale.
- Contract tests assert status, schema and streaming headers.
- Breaking changes require versioning or a compatibility window.
