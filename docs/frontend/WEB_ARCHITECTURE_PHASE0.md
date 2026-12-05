# GilaniAI `apps/web` — Phase 0 Discovery & Architectural Audit Report

**Application:** `apps/web` (Authenticated Web Application)  
**Status:** Completed Phase 0 Audit (Strict Read-Only Discovery)  
**Date:** 2026-11-30

---

## 1. Executive Summary

A comprehensive architectural discovery and code audit was conducted on `apps/web`. The application serves as the authenticated single-page application (SPA) for **Students**, **Teachers**, and **Administrators**, interfacing with the FastAPI backend (`apps/api`) and remaining strictly isolated from the public Astro marketing site (`apps/site`).

All TanStack Start / TanStack Router dependencies have been eliminated from `apps/web`. The application runs on **React 19 + Vite 8 + React Router v7 (`react-router-dom`)** and **Tailwind CSS v4**.

---

## 2. Current Frontend Architecture

```
apps/web/
├── public/
│   ├── favicon.svg
│   └── icons.svg
├── src/
│   ├── api/
│   │   ├── client.ts         # GilaniApiClient (Typed OpenAPI fetcher + SSE line parser)
│   │   ├── endpoints.ts      # Exhaustive /v1 route dictionary
│   │   └── schema.d.ts       # Generated OpenAPI 3.1 types from FastAPI
│   ├── assets/
│   ├── components/
│   │   ├── AppLayout.tsx     # Shell layout with desktop sidebar & user profile
│   │   ├── ProtectedRoute.tsx# Role-based route guard (student, teacher, admin)
│   │   └── ui/               # Primitives (Button, Card, Modal, Loader, cn)
│   ├── config/
│   │   └── env.ts            # Centralized environment variable validator
│   ├── context/
│   │   ├── AuthContext.tsx   # AuthProvider (OTP, JWT, Profile synchronization)
│   │   ├── auth-context-def.ts# Auth context & UserProfile types
│   │   └── useAuth.ts        # useAuth hook
│   ├── features/
│   │   ├── quizzes/
│   │   │   └── QuizTakeView.tsx
│   │   └── tutor/
│   │       ├── MessageBubble.tsx
│   │       ├── StreamingMarkdown.tsx
│   │       └── markdown/
│   │           ├── latexPreprocessor.ts
│   │           └── streamingAutoHealer.ts
│   ├── pages/
│   │   ├── AdminUsersPage.tsx
│   │   ├── LoginPage.tsx
│   │   ├── NotesPage.tsx
│   │   ├── PlannerPage.tsx
│   │   ├── QuizzesPage.tsx
│   │   ├── SettingsPage.tsx
│   │   ├── TeacherEscalationsPage.tsx
│   │   └── TutorPage.tsx
│   ├── App.tsx               # Root React Router v7 route definitions
│   ├── index.css             # Tailwind v4 theme & Scholarly Hearth CSS tokens
│   └── main.tsx              # React 19 createRoot bootstrap
├── vite.config.ts            # Vite + @tailwindcss/vite + @vitejs/plugin-react
└── package.json              # Clean dependency manifest (no TanStack)
```

---

## 3. Existing Route Inventory

| Current Path                  | Target Path (Spec §7)                   | Target Role / Access  | Component                | Status            |
| ----------------------------- | --------------------------------------- | --------------------- | ------------------------ | ----------------- |
| `/login`                      | `/login`                                | Public Authentication | `LoginPage`              | Functional        |
| —                             | `/register`                             | Public Authentication | `RegisterPage`           | To Be Implemented |
| —                             | `/forgot-password`                      | Public Authentication | `ForgotPasswordPage`     | To Be Implemented |
| —                             | `/reset-password`                       | Public Authentication | `ResetPasswordPage`      | To Be Implemented |
| —                             | `/auth/callback`                        | OAuth Callback        | `AuthCallbackPage`       | To Be Implemented |
| `/` (redirect $\to$ `/tutor`) | `/app`                                  | Authenticated Student | `StudentDashboard`       | To Be Implemented |
| `/tutor`                      | `/app/chat` & `/app/chat/:threadId`     | Student               | `TutorPage`              | Functional        |
| `/notes`                      | `/app/notes` & `/app/notes/:noteId`     | Student               | `NotesPage`              | Functional        |
| `/quizzes`                    | `/app/quizzes` & `/app/quizzes/:quizId` | Student               | `QuizzesPage`            | Functional        |
| `/planner`                    | `/app/planner`                          | Student               | `PlannerPage`            | Functional        |
| —                             | `/app/escalations`                      | Student               | `StudentEscalationsPage` | To Be Implemented |
| —                             | `/app/notifications`                    | Student               | `NotificationsPage`      | To Be Implemented |
| —                             | `/app/billing`                          | Student               | `BillingPage`            | To Be Implemented |
| —                             | `/app/profile`                          | Student               | `ProfilePage`            | To Be Implemented |
| `/settings`                   | `/app/settings`                         | Student               | `SettingsPage`           | Functional        |
| —                             | `/teacher`                              | Teacher               | `TeacherDashboard`       | To Be Implemented |
| `/teacher/escalations`        | `/teacher/escalations`                  | Teacher               | `TeacherEscalationsPage` | Functional        |
| —                             | `/teacher/notifications`                | Teacher               | `NotificationsPage`      | To Be Implemented |
| —                             | `/teacher/profile`                      | Teacher               | `ProfilePage`            | To Be Implemented |
| —                             | `/teacher/settings`                     | Teacher               | `SettingsPage`           | To Be Implemented |
| —                             | `/admin`                                | Admin                 | `AdminDashboard`         | To Be Implemented |
| `/admin/users`                | `/admin/users`                          | Admin                 | `AdminUsersPage`         | Functional        |
| —                             | `/admin/roles`                          | Admin                 | `AdminRolesPage`         | To Be Implemented |
| —                             | `/admin/escalations`                    | Admin                 | `AdminEscalationsPage`   | To Be Implemented |
| —                             | `/admin/feedback`                       | Admin                 | `AdminFeedbackPage`      | To Be Implemented |
| —                             | `/admin/payments`                       | Admin                 | `AdminPaymentsPage`      | To Be Implemented |
| —                             | `/admin/plans`                          | Admin                 | `AdminPlansPage`         | To Be Implemented |
| —                             | `/admin/rate-limits`                    | Admin                 | `AdminRateLimitsPage`    | To Be Implemented |
| —                             | `/admin/analytics`                      | Admin                 | `AdminAnalyticsPage`     | To Be Implemented |
| —                             | `/admin/settings`                       | Admin                 | `AdminSettingsPage`      | To Be Implemented |

---

## 4. Current Authentication and Role-Loading Flow

1. **Authentication Mode:**
   - Passwordless Email and SMS OTP authentication via FastAPI endpoints (`/v1/auth/request-otp` and `/v1/auth/verify-otp`).
   - Session tokens (JWT) are stored in `localStorage` under `gilani_auth_token`.
2. **Authoritative Role Resolution:**
   - Upon session hydration or token update, `AuthContext` calls `GET /v1/me` with `Authorization: Bearer <token>`.
   - The user profile returns `role: "student" | "teacher" | "admin"`, full name, email, phone, and onboarding status.
   - Roles are never derived from client-side state or query params.
3. **Route Protection (`ProtectedRoute`):**
   - Redirects unauthenticated users to `/login`.
   - Inspects `requiredRole` against `user.role`. If unauthorized, redirects safely back to `/`.

---

## 5. API & State Integration

1. **Centralized Client:**
   - `GilaniApiClient` located at `apps/web/src/api/client.ts`.
   - Supports bearer token injection via `getAccessToken` callback.
   - Handles standard JSON requests, multipart form uploads (for notes), and SSE chunk streaming.
2. **Schema & Endpoint Mapping:**
   - Generated TypeScript contracts (`apps/web/src/api/schema.d.ts`) directly from FastAPI's OpenAPI specification.
   - Explicit URL registry (`apps/web/src/api/endpoints.ts`) strictly mapped under `/v1/*`.
3. **State Architecture:**
   - Auth & Session state: Managed in `AuthContext`.
   - Local UI & Server State: Managed via React standard hooks (`useState`, `useEffect`, `useCallback`, `useRef`) with abort/cleanup patterns (`ignore = true`).
   - No external state bloat (Zustand/Redux are not needed; zero TanStack Query dependencies).

---

## 6. Chat and Streaming Implementation

1. **SSE Protocol:**
   - Ingests streaming responses line-by-line via `ReadableStreamDefaultReader` conforming to the Vercel AI SDK line-chunk protocol (`0:"text chunk"`).
2. **Streaming Auto-Healer (`streamingAutoHealer.ts`):**
   - Dynamically detects and balances open Markdown fences (` ``` `), unclosed KaTeX math blocks (`$$` and `\$`), and chemical syntax (`\ce{}`) during real-time token emission, preventing renderer crashing.
3. **LaTeX & Chemistry Preprocessing (`latexPreprocessor.ts`):**
   - Normalizes non-standard bracket notation (`\[...\]`, `\(...\)`) into standard KaTeX delimiters.

---

## 7. PWA and Capacitor Compatibility Assessment

1. **Capacitor Android Integration:**
   - Root `capacitor.config.ts` targets `webDir: ".output/public"`.
   - Target build output for Vite is `apps/web/dist`.
   - Needs alignment: `webDir` should point to `apps/web/dist` for Android Capacitor sync.
2. **PWA Manifest:**
   - PWA manifest (`manifest.webmanifest`) and responsive icons need to be linked in `index.html`.
3. **Hardware Back Button:**
   - Android hardware back button handler (`@capacitor/app` `backButton` listener) can be bound to React Router's navigation stack.

---

## 8. Build, Lint & Performance Assessment

- **TypeScript Compilation:** `tsc -b` passes with **0 errors**.
- **ESLint:** `eslint .` passes with **0 errors, 0 warnings**.
- **Production Bundle:**
  - `dist/assets/index.js`: ~346 KB uncompressed (~108 KB gzipped) — **well within the 250 KB gzipped budget**.
  - `dist/assets/index.css`: ~37 KB uncompressed (~7.3 KB gzipped).
  - Build time: **1.86s**.

---

## 9. Feature Parity & Migration Roadmap

### Phase 1 — Design Foundation (Approved UI Spec §3)

- Expand `index.css` to support strict semantic design tokens:
  - `background`, `surface`, `surface-muted`, `foreground`, `foreground-muted`, `border`, `primary`, `primary-foreground`, `success`, `warning`, `danger`, `focus-ring`.
- Implement `ThemeProvider` with System / Light / Dark modes and persistent client-side preference.
- Build shared UI primitives: `Dialog`, `Drawer`, `Dropdown`, `Input`, `Select`, `Tabs`, `Tooltip`, `EmptyState`, `DataTable`.

### Phase 2 — Application Shell & Nested Routing (Spec §4 & §7)

- Refactor routes to match the approved route tree:
  - Public Auth: `/login`, `/register`, `/forgot-password`, `/reset-password`, `/auth/callback`, `/verify-email`.
  - Student: `/app/*` (`/app/chat`, `/app/notes`, `/app/quizzes`, `/app/planner`, `/app/escalations`, `/app/billing`, `/app/profile`, `/app/settings`).
  - Teacher: `/teacher/*` (`/teacher/escalations`, `/teacher/notifications`, `/teacher/profile`, `/teacher/settings`).
  - Admin: `/admin/*` (`/admin/users`, `/admin/roles`, `/admin/escalations`, `/admin/feedback`, `/admin/payments`, `/admin/plans`, `/admin/rate-limits`, `/admin/analytics`, `/admin/settings`).
- Enhance `AppLayout` with collapsible desktop sidebar (expanded/collapsed states with icons/tooltips) and mobile bottom navigation with a "More" drawer.

### Phase 3 — Authentication & Onboarding (Spec §6.1)

- Complete registration, password recovery, email verification, and first-time learner onboarding screens.

### Phase 4 — Student Experience (Spec §5.1 & §6.2-6.9)

- Implement Student Dashboard (Overview with 5 logical areas: Welcome, Learning Overview, AI Tutor entry, Continue Studying, Suggested Activities).
- Refine AI Tutor 3-column desktop layout (Left: thread history, Centre: chat workspace, Right: collapsible study context).
- Add student views for Escalation status, Notifications, and Subscription & Billing.

### Phase 5 — Teacher Experience (Spec §5.2 & §6.6)

- Build Teacher Dashboard and Escalation Workspace with contextual learner information and resolution flow.

### Phase 6 — Admin Experience (Spec §5.3 & §6.10)

- Build Admin Dashboard, Role management, Platform Rate Limits, Feedback, and Analytics tables.

### Phase 7 — PWA and Android Mobile Polish (Spec §12)

- Configure `manifest.webmanifest`, offline indicators, and Capacitor back button listener.

### Phase 8 — Release Readiness & Verification (Spec §14)

- Verification across screen sizes, contrast, accessibility, route-level code splitting, and SPA fallback.

---

## 10. Recommendations & Decisions Awaiting Approval

1. **Route Prefix Alignment:** Approve moving authenticated student routes from `/tutor`, `/notes`, etc., under the `/app/*` hierarchy (`/app/chat`, `/app/notes`, `/app/quizzes`, `/app/planner`) as defined in Section 7 of the Approved Specification, providing backward-compatible redirects.
2. **Capacitor `webDir` Alignment:** Align `capacitor.config.ts` `webDir` from `.output/public` to `apps/web/dist` when ready.
3. **Proceed to Phase 1:** Authorize proceeding to **Phase 1: Design Foundation** (Semantic Tokens, Theme Provider System/Light/Dark, and core UI primitives).
