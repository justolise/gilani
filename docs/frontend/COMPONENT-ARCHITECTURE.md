# GilaniAI `apps/web` Component Architecture

## Layers

1. **Configuration (`apps/web/src/config/env.ts`)**
   - Centralizes `VITE_API_BASE_URL`, `VITE_APP_NAME`, and build mode flags.

2. **Centralized API Layer (`apps/web/src/api/`)**
   - `endpoints.ts`: Single source of truth for all `/v1/*` FastAPI route strings and query builders.
   - `client.ts`: `GilaniApiClient` handles Bearer auth headers, JSON/`204 No Content` parsing, error normalization (`ApiClientError`), multipart note upload, and SSE chat streaming (`streamMessage`).

3. **Context & Shell (`apps/web/src/context/`, `apps/web/src/components/`)**
   - `ThemeContext.tsx`: System-aware light/dark/system theme switcher persisted to `localStorage`.
   - `AuthContext.tsx`: Token storage (`gilani_token`), OTP send/verify, `/v1/me` resolution, `refreshUser()`, and sign-out.
   - `ProtectedRoute.tsx`: Role-gated wrapper (`student`, `teacher`, `admin`).
   - `AppLayout.tsx`: Collapsible desktop sidebar, compact topbar with notification/profile links, mobile bottom nav, and drawer.
   - `ErrorBoundary.tsx`: Top-level React render error boundary with retry & reload controls.

4. **Design System Primitives (`apps/web/src/components/ui/`)**
   - Semantic Tailwind v4 tokens (`background`, `surface`, `surface-muted`, `foreground`, `foreground-muted`, `border`, `primary`, `success`, `warning`, `danger`).
   - Reusable `Button`, `Card`, `Badge`, `Input`, `Modal`, `Drawer`, `EmptyState`, `Loader`.

5. **Lazy-Loaded Role Pages (`apps/web/src/pages/` & `apps/web/src/features/`)**
   - Every route component in `App.tsx` is loaded via `React.lazy()` + `Suspense` to minimize initial bundle size.
