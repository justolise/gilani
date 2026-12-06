# GilaniAI `apps/web` Route Map

All authenticated routes live inside `apps/web` (`React Router v7`). Public marketing and SEO pages remain in `apps/site` (`Astro`).

---

## Public Authentication Routes

| Route    | Component   | Notes                                                                            |
| :------- | :---------- | :------------------------------------------------------------------------------- |
| `/login` | `LoginPage` | Unified single-entry email/phone passwordless OTP login (`detectDestination()`). |

---

## Student Routes (`/app/*`, `requiredRole="student"`)

| Route                  | Component                | Notes                                                                                      |
| :--------------------- | :----------------------- | :----------------------------------------------------------------------------------------- |
| `/app`                 | `StudentDashboard`       | Overview of recent threads, study plans, quizzes, and daily rate-limit usage.              |
| `/app/chat`            | `TutorPage`              | AI Tutor streaming workspace with thread list and collapsible learning context.            |
| `/app/chat/:threadId`  | `TutorPage`              | Direct deep-link to a specific tutor conversation.                                         |
| `/app/notes`           | `NotesPage`              | Upload, search, retry, and delete curriculum notes.                                        |
| `/app/notes/:noteId`   | `NotesPage`              | Note detail view.                                                                          |
| `/app/quizzes`         | `QuizzesPage`            | Quiz generator and attempt history.                                                        |
| `/app/quizzes/:quizId` | `QuizzesPage`            | Quiz taking and server-graded results (`QuizTakeView`).                                    |
| `/app/planner`         | `PlannerPage`            | Study plan generator and daily checklist toggle.                                           |
| `/app/escalations`     | `StudentEscalationsPage` | Escalate a study thread to a teacher (with optional teacher email lookup).                 |
| `/app/notifications`   | `NotificationsPage`      | In-app notifications feed (mark read, delete, clear all).                                  |
| `/app/billing`         | `BillingPage`            | Wallet balance, rate-limit quotas, plans, and M-Pesa STK push checkout.                    |
| `/app/profile`         | `ProfilePage`            | Edit display name, curriculum, and grade level.                                            |
| `/app/settings`        | `SettingsPage`           | Theme preference, tutor style/tone/depth, data export, and OTP-confirmed account deletion. |

---

## Teacher Routes (`/teacher/*`, `requiredRole="teacher"`)

| Route                                | Component                | Notes                                                                               |
| :----------------------------------- | :----------------------- | :---------------------------------------------------------------------------------- |
| `/teacher`                           | `TeacherDashboard`       | Queue counts (`Pending`, `In Review`, `Resolved`), active preview, and quick links. |
| `/teacher/escalations`               | `TeacherEscalationsPage` | Filterable review queue (`All`, `Pending`, `In Review`, `Resolved`).                |
| `/teacher/escalations/:escalationId` | `TeacherEscalationsPage` | Escalation detail, claim (`in_review`), close, and resolution note submission.      |
| `/teacher/notifications`             | `NotificationsPage`      | Teacher notification feed (`/v1/notifications`).                                    |
| `/teacher/profile`                   | `ProfilePage`            | Instructor profile view (`/v1/me`).                                                 |
| `/teacher/settings`                  | `SettingsPage`           | Shared account settings.                                                            |

---

## Admin Routes (`/admin/*`, `requiredRole="admin"`)

| Route                   | Component                 | Notes                                                                                                 |
| :---------------------- | :------------------------ | :---------------------------------------------------------------------------------------------------- |
| `/admin`                | `AdminDashboard`          | Real platform stats (`/v1/admin/stats`, `/v1/admin/users`) and operational workspace links.           |
| `/admin/users`          | `AdminUsersPage`          | User directory, search/role filters, role assignment modal, and per-user rate-limit inspection/reset. |
| `/admin/roles`          | `AdminUsersPage`          | Alias to user & role management.                                                                      |
| `/admin/escalations`    | `AdminEscalationsPage`    | Platform-wide escalation audit and resolution modal.                                                  |
| `/admin/payments`       | `AdminPaymentsPage`       | M-Pesa transaction ledger and stuck-payment check (> 30 min pending).                                 |
| `/admin/communications` | `AdminCommunicationsPage` | Contact form submissions and newsletter subscribers.                                                  |
| `/admin/settings`       | `SettingsPage`            | Shared account settings.                                                                              |

---

## Backward-Compatible Redirects

- `/tutor` -> `/app/chat`
- `/notes` -> `/app/notes`
- `/quizzes` -> `/app/quizzes`
- `/planner` -> `/app/planner`
- `/settings` -> `/app/settings`
- `/` and `*` -> `/app`
