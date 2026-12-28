# AI usage metering and billing

## Scope of the metering foundation

Every provider invocation is represented by an immutable `commerce.ai_usage_events`
row. A logical operation uses one `operation_id`; each provider invocation within
that operation receives a distinct `provider_call_index`. This preserves fallback
and continuation costs instead of attributing every call to the last model used.

The event stores the owner or billing scope, task type, provider/model, request and
assistant-message correlation IDs where available, status, latency, raw provider
usage, normalized token counts, modality metadata, the effective price version,
provider cost, and a quoted customer-credit amount.

## Provider usage normalization

- Gemini: prompt, candidate, cached-content and thought token counts.
- OpenAI-compatible providers: prompt/completion totals, cached prompt tokens and
  reasoning-token details. Reasoning is split out of completion tokens before
  applying its separate rate.
- Anthropic: uncached input, output, cache-read and cache-creation input tokens.
- Groq: OpenAI-compatible usage when returned by the provider.

Provider-native usage is retained for reconciliation. A total-only response is
recorded as `provider_total_only`; a response with no directional token data is
recorded as `unknown`. Neither is priced as zero. Text-length estimates are not
substituted for missing provider usage.

Provider costs use the effective-dated price version and decimal arithmetic.
Cached input, cache-write input and separately reported reasoning are priced
separately. A missing price version leaves provider cost unknown. Missing customer
rates leave the quoted customer charge unknown.

## Metered operations

The current API records usage for:

- Chat provider calls, fallbacks and continuation calls.
- Quiz and study-plan generation.
- Background thread-title generation.
- RAG query embeddings and learner note embeddings.
- Global curriculum resource embeddings, recorded as platform-scoped usage events.
- Audio transcription, including provider-native usage where returned and safe
  modality metadata such as audio byte count and MIME type.

Audio transcription is deliberately not priced using ordinary text-token rates.
It requires provider/model-specific audio duration or modality tariffs before
provider cost or customer credits can be calculated.

## User and platform scopes

Learner-originated events use `billing_scope = 'user'` and a non-null user ID.
Global curriculum ingestion uses `billing_scope = 'platform'` with a null user ID.
Platform events can only be inserted under the allow-listed
`curriculum_ingestion` RLS service context and are visible to administrators,
not learners. The integration test verifies these boundaries.

Usage events are append-only and duplicate provider-call persistence is prevented
by the unique `(operation_id, provider_call_index)` constraint.

## Billing is not activated by metering

This foundation does **not** debit a learner's wallet. The quoted customer-credit
amount is a pricing calculation, not a settlement. Wallet debits must be created
only by the separate reservation/settlement service and must reference the usage
event through an idempotent wallet-ledger entry.

The initial plan-entitlement rows have zero included credits, and no model price
catalogue is seeded. This prevents an unreviewed default price from silently
charging learners. No production database or payment configuration is changed.

## Required next phase: customer billing and routing

1. Admin-only model catalogue and effective-dated price management, including
   modality tariffs and a controlled model allowlist.
2. Server-side task routing policies for chat, reasoning, marking, quizzes,
   planning, embeddings and audio, with fallback budget checks.
3. Pre-generation cost estimation and atomic credit reservations.
4. Settlement from actual provider usage, release of unused reservations, and
   explicit partial/failure handling.
5. Immutable wallet-ledger debits/refunds linked to usage events and idempotent
   operation keys.
6. Plan-included monthly credits, expiry/reset rules, purchased credits and
   M-Pesa top-up application.
7. Learner usage/credit history and admin cost, margin, provider and model reports.
8. Provider-invoice reconciliation, pricing drift alerts, spending caps and
   concurrent-spend tests.
9. End-to-end coverage for retries, fallback, partial streams, disconnects,
   duplicate payment callbacks, RLS isolation and pooled connections.

Do not enable customer charging until model prices, plan entitlements, reservation
and settlement tests, and provider reconciliation have been reviewed and pass CI.
