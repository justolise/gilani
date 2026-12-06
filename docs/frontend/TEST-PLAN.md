# GilaniAI `apps/web` Verification & Test Plan

## Automated Quality Gates (Executed on every build/CI)

1. **API Centralization Audit**
   - Command: `grep -rn "fetch(" apps/web/src`
   - Pass criteria: Only `apps/web/src/api/client.ts` calls `fetch()`.

2. **TypeScript Type Checking**
   - Command: `pnpm --filter web exec tsc --noEmit`
   - Pass criteria: Exit code `0`, zero type errors.

3. **ESLint**
   - Command: `pnpm --filter web run lint`
   - Pass criteria: Exit code `0`, zero errors and zero warnings.

4. **Production Bundle & PWA Verification**
   - Command: `pnpm --filter web run build`
   - Pass criteria: Exit code `0`; `dist/manifest.webmanifest` and `dist/icons/icon-*.png` present; initial JS chunk stays code-split via `React.lazy()`.

## Manual Role Smoke Checks

- **Auth:** `/login` accepts either email or Kenyan/E.164 phone number in one field, sends OTP, verifies, and redirects by role (`/app`, `/teacher`, `/admin`).
- **Student (`/app/*`):** Overview loads live data; AI Tutor streams SSE responses and supports Stop + Teacher Escalation; Notes upload/retry/delete; Quizzes generate and grade server-side; Study Planner toggles items; Billing initiates M-Pesa STK push and polls status; Notifications and Profile update cleanly.
- **Teacher (`/teacher/*`):** Dashboard shows real queue counts; `/teacher/escalations` filters by status and `/teacher/escalations/:id` supports Claim, Close, and Submit Resolution.
- **Admin (`/admin/*`):** Dashboard shows `/v1/admin/stats`; `/admin/users` edits roles (blocking self-demotion) and inspects/resets user quotas; `/admin/escalations`, `/admin/payments` (with stuck check), and `/admin/communications` render live records.
