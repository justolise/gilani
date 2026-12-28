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

## Payment pricing and M-Pesa settlement

Pro subscription prices and wallet top-up conversion rates are stored as
effective-dated `commerce.payment_price_versions`. The initial migration
transfers the exact legacy values (KES 500 for Pro, 1,000 credits per KES and
a KES 10 top-up minimum); it does not invent new commercial rates.

Every payment intent snapshots its price-version ID and, for a top-up, the
credit quantity calculated at checkout. A later price change affects only new
checkouts. The M-Pesa callback credits the snapshotted quantity, never a
recomputed amount using the current rate. Payment fulfilment remains in the
same transaction as its unique fulfilment marker, wallet ledger entry and
outbox event.

Administrators can inspect current and historical prices and publish new
versions through `/v1/admin/payment-prices`. Price history is append-only:
the previous version may be closed once, but its price fields cannot be edited
or deleted. Every price publication requires an audit reason.

## Admin and learner controls

Admin-only API routes under `/v1/admin/ai-billing` manage the model catalogue,
effective-dated model prices, plan credit allowances, per-operation caps,
billing activation, usage reports and reviewed shortfall write-offs. AI model
price versions cannot be edited or deleted after creation; only the previous
version's effective end may be closed when a replacement is published.

Learners can view purchased/included balances and billing-hold status through
the wallet endpoint, and their own provider usage and quoted charges through
`GET /v1/payments/ai-usage`. Provider cost and other learners' usage are not
exposed in the learner history.

Administrators can optionally set a monthly AI credit spend cap for each plan.
The cap applies per learner across all AI tasks and counts both settled charges
and outstanding reservations in the UTC calendar month. Wallet locking makes
the check safe under concurrent requests. Each reservation snapshots the cap;
if measured usage would exceed it, settlement moves the reservation to
`needs_review` and places the wallet on hold instead of charging past the limit.
A blank cap means no additional monthly limit; the existing wallet balance and
per-operation limits still apply.

## Audio transcription billing

Audio transcription uses separately configured per-minute provider and customer
rates; it is never priced as ordinary text tokens or inferred from upload bytes.
The transcription adapters preserve provider-reported duration from Gemini,
OpenAI and Groq response/usage metadata, validate that it is finite and
positive, and record which provider field supplied it. If no valid duration or
active audio tariff is available, the usage remains unpriced and the reservation
goes to `needs_review` rather than receiving a guessed charge.

## Provider invoice reconciliation

Administrators can import immutable USD invoice summaries with one aggregate
line per model and a UTC billing period. Reconciliation compares each line with
the provider cost recorded in `ai_usage_events`, including platform-owned
calls, and reports matched totals, model-level variances, usage without an
invoice line, and unpriced usage. Any unpriced event makes the result
`incomplete`; the system does not present a misleading variance or modify
learner balances. Duplicate provider invoice references are rejected.

## Expired reservation reconciliation

The background worker scans reservations that have been expired for at least
ten minutes, every five minutes. This grace period avoids racing long-running
provider requests. If immutable provider usage events exist, it settles from
those recorded quotes.
Unknown or unpriced usage remains in `needs_review` and places the wallet on a
billing hold.

An expired reservation with no usage event is also moved to `needs_review`;
it is never automatically refunded because a provider call may have completed
immediately before a worker crashed. An administrator can release it only
after review, only when no user-scoped usage event exists and no unpaid
shortfall remains. The release restores purchased credits and any included
credits whose original allowance period is still active, writes idempotent
ledger entries, and records the administrator's reason. Existing shortfall
write-offs remain separately audited.

## Billing workstreams in review

The current implementation is split into reviewable pull requests:
- PR #207 covers learner note and RAG embedding routing and reservations.
- PR #208 versions M-Pesa Pro and wallet top-up prices and snapshots them on payment intents.
- PR #209 reconciles expired reservations without unsafe automatic refunds.
- PR #210 validates provider-reported audio duration and modality tariffs.
- PRs #211–#212 import provider invoices and validate reconciliation under PostgreSQL RLS.
- PR #213 adds bounded text-operation reservation estimates for prompt/context, model limits, tool steps and fallbacks.
- PR #214 adds monthly per-learner AI credit spend caps with reservation and settlement enforcement.

All of these pull requests remain unmerged pending review and explicit release authorization.

## Remaining work before customer billing activation

1. Add a validated media-duration preflight for audio so transcription can
   use a bounded duration-based reserve without guessing from upload size.
2. Add proactive pricing drift alerts and margin reporting with an auditable
   historical credit-to-currency valuation policy.
3. Complete end-to-end tests for retries, fallback attempts, partial streams,
   disconnects, duplicate callbacks, concurrent spending, pooled-connection RLS,
   monthly allowance rollover and account billing holds.

Do not enable customer billing in production until the model catalogue and prices
are reviewed, task routing is price-aware, all user-scoped provider calls are
covered by reservations, and the end-to-end reconciliation suite is green.
