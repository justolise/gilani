# Privacy retention and deletion policy decision register

**Status:** Draft for legal and product approval — not an approved retention policy  
**Product:** GilaniAI  
**Jurisdictional review:** Kenya, including the Data Protection Act 2019 and applicable ODPC guidance  
**Policy owner:** To be assigned  
**Legal reviewer:** To be assigned  
**Approval date / effective date:** Pending

## 1. Purpose and non-negotiable boundary

This register collects the decisions required before production retention schedules or irreversible deletion behaviour can be treated as legally approved.

It is an engineering and governance worksheet, not legal advice. No retention duration, legal basis, consent rule, statutory exception or legal-hold period is asserted here. A qualified Kenyan privacy professional must review the proposed policy against the actual processing purposes, data flows, controller/processor roles, learner age groups, school relationships, contracts and applicable law.

Until approval is recorded:
- Do not introduce guessed retention deadlines.
- Do not purge or anonymise records solely because an unapproved timer elapsed.
- Continue to enforce account access revocation, export authorization, deletion-job idempotency, storage cleanup controls and auditability.
- Preserve records subject to an existing documented legal obligation or hold, with access restricted and personal data minimised where legally permitted.
- Do not use a legal hold as a general-purpose reason to retain all learner content.
- Do not use this document as a substitute for the published privacy notice or a data-subject rights process.

## 2. Required decisions

For each category, the approvers must specify the purpose, lawful basis, retention trigger, retention duration, deletion/anonymisation method, exceptions, processor dependencies and evidence of completion.

| Data category | Examples / systems | Decision required |
|---|---|---|
| Identity and account | Auth identity, profile, email, phone, school membership, role history | Retention after account closure; identity unlinking; fraud/security exceptions |
| Learner content | Conversations, messages, notes, quiz attempts, study plans, feedback | Whether and when to delete, anonymise or retain; treatment of content involving a teacher escalation |
| Uploaded files | Original uploads, derived previews, exports, temporary objects | Primary-object and replica/backup expiry; failed upload cleanup |
| AI-derived data | Embeddings, chunks, summaries, caches, retrieval indexes | Deletion propagation, derived-data lineage and backup expiry |
| Safety and escalation | Safety events, escalation metadata, reviewer actions | Narrow retention needed for safeguarding, dispute handling and legal obligations |
| Operational telemetry | Request logs, security events, traces, crash reports | Field minimisation, redaction, aggregation and retention |
| Communications | Email/SMS delivery metadata, push tokens, support messages | Channel-provider retention, opt-outs and support-case handling |
| Payments and billing | Payment intents, M-Pesa receipts, wallet ledger, AI usage, invoices | Applicable financial/tax retention; pseudonymisation; correction rather than deletion |
| Administrative audit | Role changes, exports, deletion actions, pricing changes | Integrity, access restrictions and retention period |
| Backups and replicas | Database backups, object versions, disaster-recovery copies | Expiry schedule, restore-time deletion replay and hold handling |

## 3. Decision worksheet

Complete one record per data category:

- **Category and fields:**
- **Processing purpose(s):**
- **Controller / processor roles:**
- **Lawful basis and supporting rationale:**
- **Learner age / guardian / school considerations:**
- **Retention trigger:** (for example, account closure, last activity, transaction completion, incident closure)
- **Approved duration and source:** (cite legal advice, statutory provision, contract or documented necessity)
- **Deletion or anonymisation method:**
- **Derived copies and subprocessors:**
- **Backup and disaster-recovery treatment:**
- **Legal-hold / dispute / safeguarding exceptions:**
- **Access restrictions during retention:**
- **User-facing notice and rights-request handling:**
- **Owner responsible for execution:**
- **Evidence and verification method:**
- **Approver, approval date and policy version:**

## 4. Legal holds and exceptions

The approved procedure must define:

1. Who may issue, approve, modify and release a hold.
2. The required reason, scope, data categories, affected systems and review date.
3. How a hold is linked to a deletion job without disclosing the subject's data to unauthorised operators.
4. How the hold prevents only the relevant deletion steps, rather than freezing unrelated account cleanup.
5. How access is restricted, monitored and audited while records are held.
6. How periodic review and release are enforced.
7. How a hold interacts with backups, storage objects, embeddings, exports and third-party processors.
8. How a user is informed when legally appropriate, and how a rights request is handled while a hold applies.

No administrator should be able to create an indefinite hold without a documented basis, scope, reviewer and review date.

## 5. Deletion workflow acceptance criteria

After approval is implemented, test the policy using disposable synthetic accounts:

- Deletion request requires the approved identity and OTP confirmation.
- Access is revoked at the approved point and cannot be restored by stale tokens.
- Eligible primary records, files and derived embeddings are deleted or anonymised.
- Retained records are limited to documented categories and purposes.
- Legal holds affect only the approved scope and are audited.
- Backup expiry and restore-time replay are documented and tested.
- Retries are idempotent; partial failures remain visible and recoverable.
- Completion evidence records categories/actions without retaining unnecessary learner content.
- Export and deletion status credentials are scoped, short-lived and excluded from logs.
- A cross-account test proves that one learner's export or deletion cannot affect another learner's data.

## 6. Approval record

| Role | Name | Decision | Date | Evidence / reference |
|---|---|---|---|---|
| Product owner | Pending | Pending | Pending | Pending |
| Kenyan privacy/legal reviewer | Pending | Pending | Pending | Pending |
| Security/engineering owner | Pending | Pending | Pending | Pending |
| Data/controller representative, if applicable | Pending | Pending | Pending | Pending |

**Release gate:** no production retention schedule or irreversible purge policy may be enabled based only on this draft.

---

# Historical credit-to-currency valuation decision register

**Status:** Draft for finance/product approval — not an approved accounting policy  
**Policy owner:** To be assigned  
**Finance reviewer:** To be assigned  
**Approval date / effective date:** Pending

## 1. Purpose

GilaniAI records customer credit charges and provider costs as separate financial measures. Provider invoice reconciliation can compare measured provider cost against provider invoices. It must not infer historical revenue, gross margin or customer monetary value from a current conversion rate unless an approved valuation policy establishes that treatment.

This register identifies the decisions needed before historical credit-to-currency margin reporting is enabled.

## 2. Existing boundaries

- Provider cost is measured using provider/model price versions and provider-reported usage.
- Learner credit charges are recorded in immutable wallet ledger entries.
- Purchased credits and included monthly credits are separate balances.
- M-Pesa checkout snapshots preserve the applicable payment price version and top-up quantity.
- Current provider cost in USD and customer credits are not directly comparable.
- No retroactive customer balance or historical ledger mutation is permitted as a reporting shortcut.
- This document does not approve any KES/USD exchange rate, revenue recognition treatment, tax treatment or accounting method.

## 3. Decisions finance must approve

| Topic | Decision required |
|---|---|
| Purchased credits | Monetary valuation basis at purchase, including fees, discounts and refunds |
| Included plan credits | Whether/how included credits are assigned a monetary value, and the approved allocation method |
| Promotional / bonus credits | Whether these carry revenue value or are treated separately |
| Historical price versions | Which immutable checkout and credit-price snapshot governs each cohort |
| Currency conversion | Source, timestamp, rate type and treatment of FX fees when comparing KES revenue with USD provider cost |
| Taxes and fees | Treatment of VAT, payment-provider fees, refunds, chargebacks and withholding where applicable |
| Credit consumption | Allocation order across included, purchased, promotional and adjusted credits |
| Unused balances | Treatment of unused purchased credits, expired allowances and outstanding liabilities |
| Refunds / reversals | How refunds and chargebacks affect previously consumed credits and reported revenue |
| Reporting period | Recognition date, timezone, cut-off and treatment of late provider invoices |
| Corrections | Append-only correction and restatement process with audit trail |
| Margin definition | Exact formula and included/excluded costs, with gross margin distinguished from contribution margin |

## 4. Required historical data

Before reporting is enabled, verify that the ledger and billing records preserve sufficient immutable data to reproduce each period:

- Payment intent, payment outcome and original currency amount.
- Checkout price-version ID and top-up credit quantity.
- Wallet ledger entry type, amount, source, timestamp and linked payment/reservation.
- Included-credit allowance period and consumption.
- Promotional/adjustment provenance and administrator reason.
- Refund, chargeback and correction references.
- AI usage event, effective provider/customer price version, normalized usage and settlement.
- Provider invoice reference, invoice period, currency and reconciliation status.
- FX source and rate snapshot, if the approved method requires conversion.

Missing historical inputs must be reported as unknown or excluded under the approved method; they must not be reconstructed from current prices without explicit approval.

## 5. Reporting safeguards

- Keep provider cost reconciliation available independently of customer revenue valuation.
- Keep historical margin reports disabled until finance approval and a reproducible backfill validation.
- Label incomplete/unpriced usage and missing valuation inputs explicitly.
- Do not silently treat unknown provider usage or unknown customer valuation as zero.
- Do not update customer balances, wallet ledger entries or historical checkout snapshots to make a report reconcile.
- Any restatement must be append-only, attributable and approved.
- Test calculations against hand-verified synthetic cases covering purchased, included, promotional, refunded and partially consumed credits.

## 6. Approval record

| Role | Name | Decision | Date | Evidence / reference |
|---|---|---|---|---|
| Product owner | Pending | Pending | Pending | Pending |
| Finance/accounting reviewer | Pending | Pending | Pending | Pending |
| Kenyan tax/legal reviewer, if applicable | Pending | Pending | Pending | Pending |
| Engineering owner | Pending | Pending | Pending | Pending |

**Release gate:** provider-cost reporting may continue, but historical customer-revenue and margin reporting must remain disabled until the valuation method is approved, implemented and reconciled against representative historical records.
