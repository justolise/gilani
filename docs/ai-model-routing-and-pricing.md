# AI model catalogue, pricing and task routing

## Provider and model allowlist

Administrators manage a server-side model catalogue. Provider keys are restricted to
Gemini, OpenAI, Anthropic and Groq; arbitrary provider endpoints and credentials are
never accepted from clients. Each model records supported task types, capabilities,
context/output limits, routing priority and enabled state.

Models are disabled by default. A model cannot be used by an enabled task policy
unless it is enabled, supports that task, has an active price version and its
provider credentials are configured.

## Effective-dated price history

Model prices are append-only versions. Each version records USD input/output token
rates, cached-input, cache-write and reasoning rates, optional audio per-minute
rates, customer-credit rates, effective dates and a source reference.

Creating a new version closes the previous version at the new effective timestamp.
Historical rates cannot be edited or deleted; the database trigger permits only
closing an open version. Price rows are selected by the event timestamp, so later
price changes do not rewrite historical provider cost or customer-credit quotes.

Audio transcription is priced by reported duration only when an audio-specific
per-minute tariff and duration are available. Audio tokens/bytes are never priced
using ordinary text-token rates. If duration or a tariff is missing, the usage event
remains unpriced for reconciliation.

## Task routing policy

An administrator can configure one policy per task type and plan key. A policy
contains a primary model, ordered fallback model IDs, fallback permission, maximum
input/output tokens, optional provider-cost and customer-credit caps, an enabled
flag and a monotonically increasing version.

Supported task types currently include chat, quiz generation, study-plan generation,
thread titles, RAG embeddings, note embeddings, global curriculum embeddings and
audio transcription.

The API exposes policies only to administrators. Runtime access is read-only and
limited to enabled policies. The next integration phase will make every AI feature
resolve its model from this policy rather than accepting a client-selected model.

## Safe activation

`AI_MODEL_ROUTING_ENABLED` and `AI_BILLING_ENABLED` default to false. Keep routing
disabled until models, prices, provider credentials and policies have been reviewed.
Keep billing disabled until credit reservations, settlement, refunds, wallet-ledger
idempotency and M-Pesa reconciliation are deployed and tested.

No model catalogue or price is seeded with assumed rates. Administrators must enter
verified provider pricing with a source reference. No customer debit is performed
by the model registry or pricing APIs.
