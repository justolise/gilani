# GilaniAI Architecture

## 1. Current-state architecture (verified from repository)

The current `main` branch is a single TypeScript application:

- TanStack Start/Router with React 19 and Vite.
- Vercel AI SDK for model calls and streaming.
- Supabase JS browser client.
- Supabase server-side admin client using the service-role key.
- TanStack server functions and route handlers for business logic.
- Supabase Postgres via PostgREST and SQL RPC.
- Supabase Storage references for uploaded content.
- Capacitor Android wrapper.
- Vitest tests and GitHub Actions lint/typecheck workflow.

The root package uses npm (`package-lock.json`, `npm ci` in CI). CI currently uses Node 20 and runs TypeScript typecheck and ESLint; it does not currently run the full test/build pipeline in the workflow inspected.

## 2. Target architecture

```text
                    gilaniai.site (canonical domain: VERIFY)
                                |
             +------------------+------------------+
             |                                     |
       apps/site (Astro)                     apps/web (Vite)
       public/SEO content                    authenticated SPA/PWA
                                                   |
                                         Supabase Auth (JWT)
                                                   |
                                             HTTPS Bearer
                                                   |
                                         apps/api (FastAPI)
                    +------------------------------+--------------------------+
                    |                 |             |             |           |
                Auth/JWT          Services       AI/RAG        Jobs        Storage
                    |                 |             |             |           |
                    +------------------+-------------+-------------+-----------+
                                                   |
                                      SQLAlchemy repositories
                                                   |
                                     PostgreSQL + pgvector
                                                   |
                                       provider-independent
```

External dependencies:

- Supabase Auth: retained for authentication and auth administration.
- Supabase Storage: initial storage adapter implementation.
- Redis: cache, distributed rate-limit counters and Arq queue.
- AI providers: behind one provider interface.
- Email/SMS/push providers: behind communication interfaces.
- M-Pesa/Safaricom: payment gateway integration.
- Sentry/Langfuse or selected observability providers.

## 3. Architecture boundaries

### Frontend

- Uses Supabase JS only for Auth/session lifecycle.
- Calls the API for business data.
- Does not access application tables directly.
- Does not contain service-role or database credentials.
- Uses generated OpenAPI types where practical.
- Keeps Capacitor configuration and mobile compatibility.

### API

- Owns authorization, validation and business rules.
- Verifies Supabase JWTs.
- Resolves application identity and role.
- Uses SQLAlchemy repositories for all application database operations.
- Does not issue Supabase Auth tokens.
- Does not return secrets or internal provider details.
- Exposes OpenAPI and stable JSON/SSE contracts.

### Database

- Standard PostgreSQL with documented extensions.
- SQLAlchemy models represent application-owned tables.
- Alembic is the single schema migration authority after baseline.
- RLS policies use application-owned identity functions.
- Runtime DB role is restricted and does not bypass RLS.
- Migration role is separate from runtime role.

### Storage

- Application calls a provider-neutral storage interface.
- Supabase Storage is the initial adapter.
- Future S3-compatible adapter can be introduced without changing feature services.
- Database stores storage object keys and metadata, not provider-specific signed URLs as the canonical identity.

### AI

- `providers.py` encapsulates provider/model selection.
- Prompts are versioned files.
- RAG is behind repository interfaces.
- Retrieved content is untrusted data.
- Evaluation gates apply to prompt and pipeline changes.

## 4. Proposed monorepo structure

```text
gilani/
├── apps/
│   ├── site/                         # Astro public site
│   │   └── src/{pages,content,layouts,components}
│   ├── web/                          # Vite + React + TypeScript SPA/PWA
│   │   └── src/
│   │       ├── routes/
│   │       ├── features/
│   │       ├── components/
│   │       ├── api/
│   │       ├── auth/
│   │       └── styles/
│   └── api/                          # FastAPI
│       ├── app/
│       │   ├── main.py
│       │   ├── core/                 # config, security, logging, errors
│       │   ├── api/v1/               # routers
│       │   ├── auth/                 # Supabase JWT + app identity
│       │   ├── db/
│       │   │   ├── session.py
│       │   │   ├── models/
│       │   │   └── repositories/
│       │   ├── services/             # business logic
│       │   ├── ai/
│       │   │   ├── prompts/
│       │   │   ├── providers.py
│       │   │   ├── pipeline.py
│       │   │   ├── rag.py
│       │   │   ├── grading.py
│       │   │   └── evals/
│       │   ├── storage/
│       │   ├── payments/
│       │   ├── notifications/
│       │   ├── jobs/
│       │   └── schemas/
│       ├── alembic/
│       ├── tests/
│       ├── pyproject.toml
│       └── Dockerfile
├── packages/
│   ├── ui/
│   └── config/
├── supabase/
│   ├── config.toml
│   └── migrations/                   # historical migration archive during transition
├── android/                          # existing Capacitor Android project
├── docs/
│   ├── adr/
│   ├── runbooks/
│   └── ...
├── docker-compose.yml
├── pnpm-workspace.yaml
├── turbo.json
├── MIGRATION.md
├── README.md
└── CONTRIBUTING.md
```

The current root `src/` application should remain in place during the migration. It may be moved to `legacy/` only after the replacement apps reach feature parity and the cutover is approved. Do not move or delete the current application as an early cleanup task.

## 5. Request flow: chat

1. Web app gets current Supabase access token.
2. API validates JWT issuer, signature, audience, expiry and subject.
3. API resolves or provisions `app_users` row.
4. API loads role, plan, plan expiry and learner preferences.
5. API validates thread ownership and request schema.
6. API checks Redis minute/day counters using plan limits from PostgreSQL/cache.
7. API runs prompt safety checks.
8. API retrieves personal notes and global curriculum context.
9. API selects an allowed AI model.
10. API streams UI message events compatible with the current Vercel AI SDK transport.
11. User message is persisted before generation or according to the approved retry contract.
12. Assistant output, usage, annotations and audit data are persisted.
13. Client receives terminal success/error event and reconciles thread state.

## 6. Request flow: application database access

```text
HTTP request
  -> JWT verification
  -> authenticated principal (Supabase UUID)
  -> app user/profile/role lookup
  -> business service
  -> repository
  -> SQLAlchemy session/transaction
  -> transaction-local app.user_id context
  -> RLS-protected PostgreSQL query
```

No browser-originated SQL or Supabase PostgREST query is used for application data after the migration.

## 7. Deployment boundaries

- Astro site: static/edge hosting.
- Vite web app: static hosting with SPA fallback and PWA assets.
- FastAPI API: container host with horizontal scaling.
- Arq worker: separate process/container.
- Redis: managed service or controlled self-hosted service.
- PostgreSQL: Supabase initially; another PostgreSQL provider later.
- Supabase Auth and Storage: remain external managed services in Option A.

The API and database should be in nearby regions where possible. Do not choose a database region without considering the API region, data residency, latency and backup requirements.
