# AI task routing and budget enforcement

## Activation gates

- \`AI_MODEL_ROUTING_ENABLED=false\` keeps the legacy provider selection path.
- \`AI_BILLING_ENABLED=false\` prevents new credit reservations, even if a plan entitlement is enabled.
- Plan-level \`billing_enabled\` must also be enabled before a user reservation is created.
- Neither flag is enabled by default. No provider prices or customer-credit rates are seeded.

## Policy resolution

When model routing is enabled, the API resolves an active subscription plan (or \`free\`) and looks for an enabled policy in this order:

1. Exact \`task_type + plan_key\`.
2. Wildcard \`task_type + *\`.

If neither policy exists, the operation fails closed with a service-unavailable response. The caller cannot override the policy with a preferred model.

Embedding operations continue to use their dedicated embedding-provider path. Routing policies for embedding tasks are intentionally rejected until those runtime adapters are integrated.

The primary model is attempted first. Configured fallback models are included only when \`allow_fallback\` is true. Disabled models, models that do not support the task, and providers without configured credentials are excluded. Policy order is preserved even when the client supplies a different preferred-model hint.

## Reservation and settlement

Before provider work, the credit service validates the selected provider/model chain against the active policy and reserves no more than the lower of the plan operation cap and the task-policy cap. It snapshots:

- task type and policy version;
- maximum operation credits and provider cost;
- maximum input and output tokens.

Each provider attempt records the policy version. Settlement checks the captured usage against the same policy snapshot. Exceeding the credit, provider-cost, input-token or output-token budget—or recording a different policy version—moves the reservation to \`needs_review\` and places the wallet on billing hold. It does not silently debit beyond the approved cap.

The output-token limit is passed to the provider adapter. Input-token and provider-cost limits are checked against measured provider usage at settlement; they are not estimates derived from character counts.

## Learner embedding tasks

Private note ingestion and RAG query embeddings resolve the same plan/task policy when
routing is enabled. The current pgvector schema is fixed at 768 dimensions, so only
Gemini models explicitly declaring `capabilities.embedding_dimensions=768` can be
selected. Gemini model fallbacks are attempted in configured order. Other embedding
providers remain unavailable until their adapters and dimensionality contracts are
implemented.

Each embedding batch records its actual provider token usage and routing-policy
version. A learner note-ingestion job reserves once for its operation before its first
provider call and settles against all recorded batches. RAG query embedding is metered
as its own user operation. Missing usage or price data, failed provider attempts, or
measured usage above the captured budget leaves the reservation in review and places
the wallet on billing hold. The global curriculum ingestion path remains platform
billing and is not switched to learner routing.

Enabled embedding policies require an input-token budget and provider-cost cap; they
do not require an output-token budget. The model context window must cover the
configured input budget. Provider and customer price schedules must still be explicitly
configured before billing can reserve learner credits.

## Audio transcription

Audio transcription resolves its own task policy and model because speech-to-text uses provider-specific transcription APIs. Audio charges use provider-reported duration and separate per-minute tariffs. Missing duration or missing provider/customer audio rates remains unpriced and is sent to billing review; audio bytes are never converted into guessed duration or text-token charges.
