# AI usage metering and customer billing

## Provider usage metering

Every provider invocation is represented by an immutable `commerce.ai_usage_events`
row. A logical operation uses one `operation_id`; each provider invocation within
that operation receives a distinct `provider_call_index`. This preserves
continuations and provider fallbacks as separate cost events.

Each event records its owner or billing scope, task type, provider/model, request
and assistant-message correlation IDs where available, status, latency, raw
provider usage, normalized token counts, modality metadata, the effective price
version, provider cost, and both exact and rounded customer-credit quotes.

### Provider normalization

- Gemini: prompt, candidate, cached-content and thought token counts.
- OpenAI-compatible providers: prompt/completion totals, cached prompt tokens and
  reasoning-token details. Reasoning is separated from ordinary completion output.
- Anthropic: uncached input, output, cache-read and cache-creation input tokens.
- Groq: OpenAI-compatible usage when returned by the provider.

Provider-native usage is retained for reconciliation. A total-only response is
recorded as `provider_total_only`; a response with no directional token data is
recorded as `unknown`. Neither is priced as zero. Text-length estimates are not
substituted for missing provider usage.

Provider costs use effective-dated price versions and decimal arithmetic.
Cached input, cache-write input and reasoning can have separate rates. A NULL
specialized rate inherits the normal input/output rate; an explicit zero is a
deliberately free rate. Missing price versions leave provider cost unknown.
Missing customer rates leave the customer quote unknown.

The exact decimal customer quote is retained per provider call. Settlement sums
the exact values for the entire logical operation and rounds up once, avoiding
the overcharge that would result from rounding every fallback or continuation
individually.

## Metered operations

The API records usage for:

- Chat provider calls and continuations.
- Quiz and study-plan generation.
- Background thread-title generation.
- RAG query embeddings and learner note embeddings.
- Global curriculum resource embeddings as platform-scoped usage events.
- Audio transcription, including provider usage when returned and safe modality
  metadata such as audio byte count and MIME type.

Audio usage is metered but is not priced as ordinary text tokens. Customer billing
for audio is blocked until duration/modality tariffs are implemented and verified.

## User and platform scopes

Learner-originated events use `billing_scope = 'user'` and a non-null user ID.
Global curriculum ingestion uses `billing_scope = 'platform'` with a null user ID.
Platform events can only be inserted under the allow-listed
`curriculum_ingestion` RLS service context and are visible to administrators,
not learners.

Usage events are append-only. Duplicate provider-call persistence is prevented
by the unique `(operation_id, provider_call_index)` constraint.

## Credit reservation and settlement

The wallet keeps two separate balances:

- `balance_tokens` is the legacy database column for purchased GilaniAI credits.
  These are not provider tokens and do not expire.
- `included_credits_remaining` is the current plan's monthly included allowance.
  It resets by UTC calendar month and is tracked separately from purchased credits.

A plan's `billing_enabled` flag defaults to false. No model prices are seeded and
the seeded plan allowances/caps are zero. Therefore existing learners remain in
metering-only mode until an administrator deliberately configures and enables
billing.

For an enabled plan:

1. The API checks that at least one enabled model for the requested task has an
   active customer price.
2. Before provider work, it locks the learner wallet and reserves the configured
   maximum operation allowance (or a smaller explicit reservation).
3. Included credits are reserved first, then purchased credits.
4. Each reserve/refund/adjustment is written to the immutable wallet ledger and
   linked to the reservation. Provider-call attribution rows link the ledger to
   individual usage events.
5. After generation, the service sums exact customer quotes for all provider
   calls and settles the operation. Unused purchased credits are refunded.
   Unused included credits are refunded only if their original monthly period
   has not expired.
6. If usage is unknown/unpriced, or actual charges exceed the reserve and the
   learner cannot cover the difference, the reservation enters
   `needs_review` and the wallet is put on billing hold. Unknown usage is never
   silently treated as free.

Reservations are idempotent by operation ID. Wallet rows are locked during
reservation and settlement to prevent concurrent requests from spending the
same balance. Financial ledger rows and provider usage events are append-only.

## Admin and learner controls

Admin-only API routes under `/v1/admin/ai-billing` manage the model catalogue,
effective-dated model prices, plan credit allowances, per-operation caps,
billing activation, usage reports and reviewed shortfall write-offs. Price
versions cannot be edited or deleted after creation; only the previous version's
effective end may be closed when a replacement price is published.

Learners can view purchased/included balances and billing-hold status through
the wallet endpoint, and their own provider usage and quoted charges through
`GET /v1/payments/ai-usage`. Provider cost and other learners' usage are not
exposed in the learner history.

## Remaining work before customer billing activation

1. Build task-specific model routing policies and an explicit provider/model
   allowlist so fallback can only use models with active price versions.
2. Replace the full operation-cap reservation with a bounded preflight estimator
   based on the actual prompt, context window, output cap, tool steps and fallback
   budget; retain a strict server-side maximum.
3. Add duration-based audio tariffs and safely extract/validate audio duration.
4. Attribute user RAG embedding charges to the parent operation or explicitly
   designate them as platform overhead; do not leave unreserved user-scoped costs.
5. Replace hardcoded M-Pesa top-up conversion and plan pricing with admin-managed,
   effective-dated product prices and auditable fulfilment.
6. Add scheduled reconciliation for stale reservations and provider invoice
   comparisons, pricing drift alerts, spending caps and margin reporting.
7. Add end-to-end tests for retries, fallback attempts, partial streams,
   disconnects, duplicate callbacks, concurrent spending, pooled-connection RLS,
   monthly allowance rollover and account billing holds.

Do not enable customer billing in production until the model catalogue and prices
are reviewed, task routing is price-aware, all user-scoped provider calls are
covered by reservations, and the end-to-end reconciliation suite is green.
