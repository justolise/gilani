# Phase 0: Web Application Architecture & Migration Discovery Report

**Classification:** Engineering Architecture & Migration Standard  
**Document Owner:** Principal React Architect & Frontend Lead  
**Scope:** `apps/web` (Authenticated GilaniAI Web Application)  
**Strict Application Boundaries:**

- `apps/api`: FastAPI production backend (owns all data, logic, RLS, auth, and AI).
- `apps/site`: Astro public website (owns homepage, marketing, about, legal, SEO, and public pricing).
- `apps/web`: React 19 + Vite + TypeScript (owns ONLY authenticated product experiences, onboarding, student/teacher/admin tools, and Capacitor Android bridge).

---

## 1. Current Web Architecture Assessment

The legacy frontend (`src/`) was previously coupled to TanStack Start / TanStack Router with mixed server functions.
Under Phase 1 and Phase 9 monorepo foundations:

- `apps/web` was scaffolded with React 19 + Vite 8.
- An initial typed OpenAPI client was created at `apps/web/src/api/client.ts` and `apps/web/src/api/endpoints.ts`.
- `react-router-dom` v7 was installed as the standard SPA routing technology, eliminating TanStack Router and TanStack Start from the client app.
- Build output (`pnpm --filter web run build`) compiles cleanly in ~1.3 seconds with a compact gzipped bundle of ~93KB.

---

## 2. Authenticated Route Inventory & Boundary Classification

All public routes belong strictly to **`apps/site` (Astro)**. The authenticated routes below belong exclusively to **`apps/web`**:

| Route Path             | Responsibility                                    | Role Access     | Legacy Source                                          |
| :--------------------- | :------------------------------------------------ | :-------------- | :----------------------------------------------------- |
| `/login`               | Passwordless Email & SMS OTP Login/Registration   | Public / Guest  | `src/routes/login.tsx`                                 |
| `/onboarding`          | Initial Curriculum & Grade Level Selection        | Authenticated   | `src/client/components/auth/CompleteProfileForm.tsx`   |
| `/tutor`               | AI Study Tutor conversation list & active session | Student         | `src/routes/_authenticated/tutor.tsx`                  |
| `/tutor/:threadId`     | Specific conversation session with SSE streaming  | Student         | `src/routes/_authenticated/tutor.$threadId.tsx`        |
| `/notes`               | Upload revision notes & inspect RAG processing    | Student         | `src/routes/_authenticated/tutor.documents.tsx`        |
| `/quizzes`             | Self-assessment quizzes list & generation         | Student         | `src/routes/_authenticated/tutor.quizzes.tsx`          |
| `/quizzes/:quizId`     | Active quiz sitting with server-side grading      | Student         | `src/routes/_authenticated/tutor.quizzes_.$quizId.tsx` |
| `/planner`             | 7-day personalized revision schedule              | Student         | `src/routes/_authenticated/tutor.planner.tsx`          |
| `/settings`            | GDPR data export, language, account deletion      | Student / All   | `src/routes/_authenticated/settings.tsx`               |
| `/teacher/escalations` | Teacher queue for student question resolution     | Teacher / Admin | `src/routes/_authenticated/teacher/escalations.tsx`    |
| `/admin/users`         | User directory, role elevation, stuck payments    | Admin           | `src/routes/_authenticated/admin/users.tsx`            |

_Note: Public landing, pricing, terms, cookies, FAQ, and contact belong to `apps/site` (Astro) and will NOT be duplicated in React._

---

## 3. Proposed React Router Route Tree

Using standard declarative React Router v7 data routing:

```tsx
<BrowserRouter>
  <AuthProvider>
    <Routes>
      {/* Guest / Auth Routes */}
      <Route path="/login" element={<LoginPage />} />
      <Route
        path="/onboarding"
        element={
          <ProtectedRoute>
            <OnboardingPage />
          </ProtectedRoute>
        }
      />

      {/* Main Authenticated Application */}
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/tutor" replace />} />

        {/* Student Domain */}
        <Route path="tutor" element={<TutorPage />} />
        <Route path="tutor/:threadId" element={<TutorPage />} />
        <Route path="notes" element={<NotesPage />} />
        <Route path="quizzes" element={<QuizzesPage />} />
        <Route path="quizzes/:quizId" element={<QuizDetailView />} />
        <Route path="planner" element={<PlannerPage />} />
        <Route path="settings" element={<SettingsPage />} />

        {/* Teacher Domain */}
        <Route
          path="teacher/escalations"
          element={
            <ProtectedRoute requiredRole="teacher">
              <TeacherEscalationsPage />
            </ProtectedRoute>
          }
        />

        {/* Admin Domain */}
        <Route
          path="admin/users"
          element={
            <ProtectedRoute requiredRole="admin">
              <AdminUsersPage />
            </ProtectedRoute>
          }
        />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  </AuthProvider>
</BrowserRouter>
```

---

## 4. Proposed Target Folder Structure (`apps/web`)

```text
apps/web/src/
├── app/
│   ├── App.tsx                   # Main route tree & top-level layout
│   └── providers/                # Theme, Layout, and App-level providers
├── api/
│   ├── client.ts                 # GilaniApiClient (Typed HTTP & SSE reader)
│   ├── endpoints.ts              # Canonical FastAPI v1 URLs
│   └── schema.d.ts               # OpenAPI generated TypeScript types
├── auth/
│   ├── auth-context.ts           # Context definition & types
│   ├── auth-provider.tsx         # Passwordless OTP & token manager
│   ├── auth-guards.tsx           # ProtectedRoute component
│   └── use-auth.ts               # Hook export
├── components/
│   ├── ui/                       # Radix / Tailwind button, dialog, input primitives
│   ├── layout/                   # AppLayout, Sidebar, MobileNav, Header
│   └── common/                   # RenderErrorBoundary, Loader, ConfirmDialog
├── features/
│   ├── tutor/                    # ChatInput, MessageBubble, StreamingMarkdown
│   ├── notes/                    # NoteUploadModal, NoteCard, DocumentSkeleton
│   ├── quizzes/                  # QuizCard, QuizAttemptSession, QuestionRenderer
│   ├── planner/                  # 7-day schedule view, item completion toggles
│   ├── teacher/                  # EscalationList, ResolutionModal
│   ├── admin/                    # UserTable, RoleDialog, StuckPaymentsView
│   └── settings/                 # ExportModal, DeletionOtpCard, ConsentToggles
├── pages/                        # Page-level composition wrappers
├── styles/                       # Tailwind, Markdown, and KaTeX CSS
└── main.tsx                      # DOM root mount
```

---

## 5. Current-to-Target File Migration Map

| Legacy Component                                    | Target Location in `apps/web`          | Migration Status |
| :-------------------------------------------------- | :------------------------------------- | :--------------- |
| `src/client/components/tutor/TutorThreadView.tsx`   | `features/tutor/TutorThreadView.tsx`   | Pending Port     |
| `src/client/components/tutor/StreamingMarkdown.tsx` | `features/tutor/StreamingMarkdown.tsx` | Pending Port     |
| `src/client/components/tutor/MessageList.tsx`       | `features/tutor/MessageList.tsx`       | Pending Port     |
| `src/client/components/notes/NoteUploadModal.tsx`   | `features/notes/NoteUploadModal.tsx`   | Pending Port     |
| `src/client/components/notes/NoteCard.tsx`          | `features/notes/NoteCard.tsx`          | Pending Port     |
| `src/client/components/admin/AdminUsersPage.tsx`    | `features/admin/AdminUsersPage.tsx`    | Pending Port     |
| `src/client/components/teacher/EscalationsPage.tsx` | `features/teacher/EscalationsPage.tsx` | Pending Port     |
| `src/client/components/settings/SettingsPage.tsx`   | `features/settings/SettingsPage.tsx`   | Pending Port     |
| `src/client/components/math-text.tsx`               | `components/common/MathText.tsx`       | Pending Port     |
| `src/client/components/ui/*.tsx`                    | `components/ui/*.tsx`                  | Pending Port     |

---

## 6. Migration Risks & Mitigation Strategy

1. **Rich Math & Chemistry Rendering Bundle Overhead**:
   - _Risk_: Importing KaTeX, `mhchem`, and Mermaid directly into the main bundle could push initial JS size over the 250KB performance target.
   - _Mitigation_: Dynamically code-split and lazy-load Mermaid and Math renderers via `React.lazy()` so the initial dashboard loads instantly.
2. **Capacitor Android Back Navigation**:
   - _Risk_: Android hardware back-button could exit the application instead of navigating back in React Router.
   - _Mitigation_: Port `useBackButton.ts` using `@capacitor/app` to integrate directly with React Router's `navigate(-1)`.
3. **SSE Streaming Buffering**:
   - _Risk_: Mobile browsers on slow connections buffering chunks.
   - _Mitigation_: Leverage the existing 20ms client smoothing buffer and `X-Accel-Buffering: no` headers.

---

## 7. Phased Implementation Plan

- **Phase 1: Foundation & Shared UI Primitives (Immediate Next Step)**
  - Port Radix/Tailwind button, input, dialog, and card primitives into `apps/web/src/components/ui/`.
  - Wire Tailwind/CSS design tokens into `apps/web/src/index.css`.
- **Phase 2: Tutor & SSE Streaming Feature**
  - Port `StreamingMarkdown`, `MessageBubble`, and `ChatInput` with KaTeX math rendering.
- **Phase 3: Notes, Quizzes & Study Planner Features**
  - Port notes upload modal, quiz assessment session, and 7-day planner schedule.
- **Phase 4: Teacher, Admin & Settings Features**
  - Port teacher escalation resolution, admin role management, and GDPR deletion modals.
- **Phase 5: Capacitor Android & PWA Integration**
  - Connect hardware back navigation and offline service worker caching.
