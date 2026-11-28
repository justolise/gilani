# GilaniAI Architecture & Database Portability Documentation

**Status:** Draft baseline for review  
**Prepared:** 26 November 2026  
**Repository audited:** `justolise/gilani`, `main`  
**Audit basis:** Current public repository tree/source and `GilaniAI Technical Documentation.pdf`

> This documentation separates verified repository facts from proposed target design. Items marked **VERIFY** require access to the live Supabase database, deployment settings, or product-owner confirmation. This is an implementation baseline, not evidence that the migration has been completed.

## Document index

| Document                                           | Purpose                                                                   |
| -------------------------------------------------- | ------------------------------------------------------------------------- |
| [Product requirements](01-product-requirements.md) | Product scope, users, goals, non-goals, acceptance criteria               |
| [Architecture](02-architecture.md)                 | Current and target architecture, components, boundaries                   |
| [Business logic](03-business-logic.md)             | Canonical rules for auth, roles, tutoring, RAG, payments and operations   |
| [Database portability](04-database-portability.md) | Schema, identity, RLS, migrations, repositories and provider independence |
| [API contracts](05-api-contracts.md)               | API conventions, endpoint domains, streaming and errors                   |
| [Migration execution plan](06-migration-plan.md)   | Phases, sequencing, rollout, rollback and gates                           |
| [Testing and quality](07-testing-and-quality.md)   | Unit, integration, contract, security, AI and performance tests           |
| [Security and privacy](08-security-and-privacy.md) | Threat model, data handling, secrets, minors and operational controls     |
| [Operations runbooks](09-operations-runbooks.md)   | Incident, backup, restore, payment reconciliation and provider migration  |
| [Repository audit](10-repository-audit.md)         | Verified findings, known gaps and verification register                   |

## How to use this documentation

1. Review the product requirements and business rules.
2. Resolve all product decisions marked **DECISION REQUIRED**.
3. Complete the live database and deployment audit.
4. Approve architecture decision records before implementation.
5. Implement one vertical slice at a time; keep the current production app working.
6. Update this documentation and the migration tracker in every relevant pull request.

## Source-of-truth rules

- The repository is the source of truth for current implementation.
- The technical PDF is the source of the intended migration architecture and stated product behavior.
- The live Supabase schema is the source of truth for production database state.
- This document is the proposed target contract, not a claim that every listed feature or table has been verified in production.
- Never infer that a table, RPC, trigger, policy, scheduled job or webhook exists solely because application code references it.

## Baseline principles

- Preserve existing user UUIDs and user data.
- Retain Supabase Auth for this project phase.
- Make application data access independent of Supabase PostgREST and RPC.
- Use standard PostgreSQL features where practical.
- Keep one authoritative schema migration system.
- Preserve existing user-visible behavior and API/stream contracts during the migration.
- Prefer additive, reversible changes and tested rollback procedures.
