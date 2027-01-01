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

## Preflight credit reservation estimates

Chat, quiz and study-plan operations estimate their reserve before calling a
provider. The estimate includes the system prompt, actual request/context text,
and chat tool definitions. It uses a conservative UTF-8 byte estimate, each
candidate model's context window and output cap, the configured tool-step
budget, and every model that may be attempted in the ordered fallback chain.
The estimator applies a 20% reserve buffer and refuses requests whose estimated
token use exceeds the configured task policy or model context window.

The resulting reserve is still bounded by the plan/task operation-credit cap.
A model without an explicit context window or output limit cannot be used for
customer-billed text generation. Settlement continues to use measured provider
usage and captured immutable price versions; estimates are never used as the
final customer charge. Audio transcription still reserves the strict operation
cap until a validated media-duration preflight is available. Audio duration is
never guessed from upload size.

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

## Provider invoice variance alerts

When an administrator imports an immutable provider invoice, the API reconciles
its model-level lines against recorded provider usage. Any model variance above
the existing USD 0.01 reconciliation tolerance, or any model with unpriced usage
events, queues a durable administrator email alert in the transactional outbox.
The alert includes provider, invoice period, model, reported/metered variance
and counts of unpriced usage only; it contains no learner identity, prompt,
conversation or account payload. Alert delivery uses the
existing retry policy and is committed with the invoice import, so a failed
email does not roll back the immutable invoice record.

The alert is an operational signal, not an automatic price change, learner
charge, refund or wallet adjustment. Margin reporting remains separate until
an approved historical credit-to-currency valuation policy exists.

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

## Implemented billing safeguards

The current review stack covers the following controls:

- Server-owned model catalogue, effective-dated provider/customer prices and task routing policies.
- Learner chat, quiz, study-plan and embedding reservations with measured provider usage and immutable price snapshots.
- M-Pesa Pro and wallet top-up price versions, with checkout snapshots so later price changes cannot reprice pending payments.
- Five-minute reconciliation of expired AI reservations; ambiguous or unpriced operations move to review instead of being automatically refunded.
- Provider-reported audio duration validation and modality-specific tariffs. Missing duration remains unpriced.
- Provider invoice import and reconciliation against user- and platform-scoped metered usage.
- Prompt-aware bounded reservations for text tasks, monthly learner spend caps and settlement-time cap rechecks.
- Regression coverage for duplicate M-Pesa callbacks, concurrent reservation/fulfilment claims, monthly allowance rollover, pooled-connection RLS isolation, fallback routing, partial streams, client disconnects and billing holds.
- Admin email alerts, delivered through the transactional outbox, whenever an immutable AI model price version is created; the notice includes the effective date and source reference and does not modify historical charges.
- Global and per-provider monthly USD spend ceilings with shared database locking, outstanding reservation accounting and fail-closed handling for unbounded operations.

All feature switches remain off by default. The stack is not production billing approval.

## Global and per-provider spend ceilings

Administrators can configure a UTC-calendar-month USD ceiling for the combined
AI provider spend and independent ceilings for Gemini, OpenAI, Anthropic and
Groq through the admin-only `/v1/admin/ai-billing/spend-limits` API. The
`global` path key controls the combined ceiling; provider keys control
provider-specific ceilings. Limits are disabled by default and require an
explicit admin update to activate.

Before an AI operation starts, the API reserves the routing policy's maximum
provider cost under a PostgreSQL transaction-scoped advisory lock shared by
all API replicas. It checks metered provider cost plus outstanding reservations
against the enabled global and candidate-provider limits. Fallback candidates
each reserve the full operation cost cap, intentionally choosing conservative
headroom over risking provider overspend before the fallback path is known.
When provider calls are recorded and the operation settles, the reservation is
released from the outstanding-reserve total and actual provider usage becomes
the spend source. Unknown or unpriced calls remain in review and retain their
reservation rather than being treated as zero-cost.

If any relevant ceiling would be exceeded, the operation is rejected before
provider work. If spend ceilings are enabled but the routing policy has no
provider-cost cap, the operation fails closed until the policy is configured.
Admin changes are audited. No default dollar thresholds are seeded: finance or
the service owner must explicitly set limits based on approved budgets.

## Remaining work before customer billing activation

1. Add automated provider pricing-drift detection against authoritative provider price sources. The current outbox alert reports admin-created price-version changes; it does not independently verify provider websites or calculate a drift threshold.
2. Add operational dashboards for invoice variance, unpriced provider usage, stale-reservation reconciliation failures and the administrator review queue.
3. Run the complete stack against staging with synthetic accounts and provider/payment sandbox credentials. Verify that the routing and billing switches remain disabled until model prices, customer credit rates, plan entitlements and budgets have been reviewed.
4. Complete the combined billed-operation integration journey for provider fallback attempts and interrupted/partial streams, verifying every provider attempt is recorded and settlement uses the final measured usage.
5. Complete the production activation runbook, including pricing approval, reconciliation ownership, incident response, refund/write-off authority and rollback criteria.

Do not enable customer billing in production until the model catalogue and prices are reviewed, all user-scoped provider calls are reserved and metered, reconciliation and financial alerts are operational, and the staging acceptance suite is green.
