# GilaniAI Cross-Platform UI QA

## Purpose

Validate the completed UI/UX modernisation across the web application and native Android app. This phase is verification-first: make only targeted fixes for reproducible defects. Do not redesign screens, change backend contracts, alter authentication or persistence, or weaken privacy boundaries to make a test pass.

## Validation status

All items start as **Not run** until evidence is recorded. A CI build passing does not replace visual testing on a real Android device.

| Area | Target | Status | Evidence / defect |
|---|---|---|---|
| Web desktop layout | Chrome, 1440 × 900 | Not run | |
| Web tablet layout | Chrome, 768 × 1024 | Not run | |
| Web mobile layout | 390 × 844 | Not run | |
| Web narrow layout | 320 × 568 | Not run | |
| Android native layout | Small and standard Android phones | Not run | |
| Light and dark themes | Web and Android | Not run | |
| Keyboard and focus | Web keyboard-only navigation | Not run | |
| Screen-reader semantics | Web and Android | Not run | |
| Larger text / display scaling | Android | Not run | |
| Software keyboard | Android Tutor and form screens | Not run | |
| Reduced motion | Web and Android where supported | Not run | |
| Slow / interrupted network | Web and Android | Not run | |
| Regression flows | Tutor, Notes, Quizzes, Dashboard, Planner, Profile, Settings, Notifications | Not run | |

## Web visual and responsive checks

Run each viewport in the Playwright configuration at apps/web/playwright.config.ts: desktop Chrome (1440 × 900), tablet (768 × 1024), mobile (390 × 844), and narrow mobile (320 × 568).

- [ ] No horizontal page overflow, clipped content, overlapping controls, or inaccessible dialogs.
- [ ] Navigation, page headers, cards, tables, filters, and action menus remain usable at each width.
- [ ] Light and dark themes preserve the parchment/terracotta and charcoal/terracotta identity.
- [ ] Loading, empty, error, offline, and retry states remain legible and actionable.
- [ ] Focus is visible; tab order is logical; controls have accessible names and state.
- [ ] Forms remain usable with browser zoom and larger text.

## Android native checks

Use a small and a standard Android phone, not only an emulator screenshot.

- [ ] No clipped or overlapping content; scrolling reaches the final action on every screen.
- [ ] Bottom navigation, More menu, back navigation, and modal dismissal behave correctly.
- [ ] Tutor composer remains visible above the software keyboard; input and send controls remain reachable.
- [ ] Attachment previews, upload progress, ready/failed states, remove, and retry remain understandable.
- [ ] Note detail, quiz attempt/results, planner filters, profile/settings forms, and notification actions remain usable.
- [ ] Interactive targets are at least approximately 44 × 44 dp where practical.
- [ ] Screen-reader labels, roles, hints, selected/disabled states, and reading order are meaningful.
- [ ] Larger system font/display settings do not hide essential actions.
- [ ] Permission-denied and notification-disabled states explain how to recover.

## Feature regression flows

### Tutor
- [ ] Open an existing conversation, switch threads, and send a message.
- [ ] Verify streaming completion, stop/retry/regenerate, copy, share, and feedback actions.
- [ ] Verify dictation inserts speech into the composer and does not depend on the keyboard microphone.
- [ ] Verify audio attachments transcribe in the background without transcript UI.
- [ ] Verify up to five attachments show correct previews, file details, progress, ready/failed states, retry, and removal.
- [ ] Verify ordinary chat attachments and audio transcripts do not enter personal RAG unless explicitly saved.
- [ ] Verify maths, chemistry, code, and long messages remain readable.

### Notes
- [ ] Search, status filters, grid/list view, open, retry, delete confirmation, and tutor handoff work.
- [ ] Processing and failed states remain clear; a failed document can be retried.
- [ ] Only explicitly saved notes/documents appear in the personal knowledge library.

### Quizzes
- [ ] Generate a quiz using curriculum/topic/difficulty/question-count controls.
- [ ] Navigate questions, select answers, submit, and review explanations/results.
- [ ] Verify attempt history and weak-topic feedback use server-backed data.
- [ ] Verify deletion requires confirmation.

### Dashboard and Planner
- [ ] Dashboard daily study entries match the active plan's scheduled sessions.
- [ ] Planner summary counts and All/Today/Upcoming/Overdue/Completed filters are correct.
- [ ] Task completion persists after refresh; plan deletion requires confirmation.

### Profile, Settings, Notifications
- [ ] Profile edits persist and display the updated identity/study context.
- [ ] Theme and tutor preferences persist after app reload.
- [ ] All/Unread notification filters and read/delete actions update unread counts.
- [ ] Optional revision reminders do not suppress required security/account notifications.
- [ ] Export and account-deletion confirmation flows remain protected and functional.

## Automated checks currently configured

The repository CI workflow at .github/workflows/ci.yml runs:

- Web TypeScript type-check, ESLint, Markdown/LaTeX tests, and Vite build.
- Mobile TypeScript type-check, mobile unit tests, ESLint, and Android Expo export.
- Python API validation and PostgreSQL/pgvector migration/reliability integration checks.

The Playwright configuration defines desktop, tablet, 390px mobile, and 320px mobile projects. The current CI workflow does **not** invoke Playwright. The existing smoke tests cover login rendering, unauthenticated app redirection, public pages, and horizontal overflow; they do not authenticate and exercise the learner workspace. Do not report full authenticated cross-platform E2E coverage until it is implemented and run.

## Defect handling and sign-off

For every defect, record the screen, platform, viewport/device, reproduction steps, expected result, actual result, and screenshot or test output. Fix only reproducible defects in the smallest relevant scope, then rerun the affected regression and the full applicable CI checks.

Sign off only when:
- [ ] CI is green for the final commit.
- [ ] Web visual checks are completed at all four configured viewports.
- [ ] Native Android checks are completed on a small and standard device.
- [ ] Accessibility and feature regression checks are completed.
- [ ] No unresolved critical/high-severity defects remain.
- [ ] Privacy boundaries and existing API/authentication behaviour are verified unchanged.
