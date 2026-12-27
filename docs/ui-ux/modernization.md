# GilaniAI UI/UX Modernisation

## Direction

Modernise the existing web and Android experiences without replacing the GilaniAI visual identity or changing backend contracts. Retain the established warm parchment / terracotta light theme and charcoal / terracotta dark theme. Share design principles and tokens while allowing web and native mobile to use platform-appropriate layouts.

## Foundation delivered in this phase

- Added reusable web page-frame, page-header, eyebrow, description and surface primitives.
- Added consistent focus-visible treatment, minimum touch-target utility, reduced-motion handling and responsive page-header behaviour.
- Aligned browser theme-color metadata with the actual light and dark application surfaces.
- Applied the shared page framing to the student dashboard, notes, quizzes, planner, profile, settings and notifications pages.
- Applied a constrained responsive workspace frame to the tutor without changing its conversation behaviour.
- Refined the native Android dashboard's type scale, card hierarchy, spacing and touch target sizing while retaining its existing API-backed data.

## Tutor and attachment interaction polish delivered in Phase 2

- Increased web and Android message-action, composer and attachment-removal touch targets to approximately 44px.
- Added programmatic progress values and accessible labels to attachment upload progress indicators.
- Exposed the selected helpful / not-helpful response state to assistive technology.
- Added an accessible name and keyboard shortcut guidance to the web tutor composer.
- Made Android attachment preview and retry affordances clearer to screen readers.
- Preserved existing upload limits, retry flow, thread history, streaming, dictation and attachment persistence behaviour.

## Notes library and document detail polish in Phase 3

- Added server-side search in the web notes client using the existing API's title-and-summary search parameter.
- Added processing-status filters and grid/list presentation controls to the web study library.
- Made the web registry count reflect the server result total and kept processing-state refreshes aligned with the active search and status filter.
- Improved Android note-card semantics by separating the open-note action from card-level actions, adding accessible names, and confirming destructive deletion.
- Added an accessible upload progress indicator and clearer processing / failed states in the Android note detail view.
- Kept existing upload, indexing, retry, delete, tutor handoff, quotas and personal RAG behaviour unchanged.

## Quiz creation, attempts and results in Phase 4

- Exposed the existing difficulty and question-count controls by default in the web quiz generator and aligned the minimum selection with the existing 3–15 question practice presets.
- Added API-backed learning progress summaries, including attempts, average score, answered questions, correct answers and topics flagged for review.
- Added topic search and difficulty filters to the saved quiz library, with a distinct no-match state.
- Added previous-question navigation to the web attempt flow while retaining server-checked answers and the existing one-answer-per-question rule.
- Added a post-submission answer review using the explanations already returned during answer checking, plus the server's safe weak-topic summary.
- Improved Android quiz progress visibility, result summaries, weak-topic feedback and accessible quiz deletion confirmation.
- Kept generation, grading, attempt limits, answer-key protection, quotas, revision tracking and persistence on the existing backend APIs.

## Dashboard and planner hierarchy in Phase 5

- Added a daily study section to the web and Android dashboards using the current plan's scheduled sessions.
- Added planner progress summaries for total sessions, completed sessions, sessions due today and overdue sessions.
- Added All, Today, Upcoming, Overdue and Completed task filters to web and Android planners.
- Added confirmation before deleting a study plan.
- Kept task completion on the existing API and did not add unsupported task-rescheduling behaviour or alter generated schedules.

## Profile, settings and notifications in Phase 6

- Clarified the web profile as account identity plus a focused learner study context, using only profile fields already supported by the API.
- Improved settings appearance controls with explicit selected-state semantics and keyboard-visible focus treatment.
- Added an All / Unread filter to the web and Android notification centres.
- Added a confirmation before clearing all web notifications and made notification deletion/read actions easier to reach and identify with assistive technology.
- Grouped the Android More screen identity details more clearly and improved accessible labels and touch targets for profile and notification actions.
- Kept optional revision reminders separate from security and account notifications; no new notification preference can suppress required account/security messages.
- Preserved existing profile, settings, notification, push-permission, account export and account-deletion APIs.

## Screen experience principles

### Tutor
- Keep the conversation as the primary focus.
- Preserve thread history, streaming, dictation, attachment previews and all existing message actions.
- Desktop may use contextual side panels; mobile must keep the composer accessible above the keyboard.
- Do not show background audio transcription UI or silently add chat attachments/transcripts to personal RAG.

### Quizzes
- Separate quiz creation, taking and results.
- Make question progress, answer selection, submission and explanations clear.
- Preserve autosave/attempt semantics and weak-topic feedback where implemented.

### Notes
- Present personal documents as a study library with searchable content and clear processing states.
- Preserve upload progress, retry, delete, document preview and tutor handoff.
- Keep ordinary chat attachments separate from the learner's saved notes/RAG library.

### Dashboard
- Prioritise today's work, learning progress, revision due, recent activity and quick actions.
- Only show statistics backed by real API data.
- Keep mobile cards readable and actions easy to reach.

### Planner
- Make dated tasks, completion, rescheduling and exam context easy to scan.
- Preserve generated plan data and existing task completion behaviour.

### Profile and settings
- Keep learner identity and learning preferences in Profile.
- Keep application behaviour, privacy, appearance and security controls in Settings.
- Avoid collecting unnecessary personal data.

### Notifications
- Make unread state, category, date, mark-read and destination clear.
- Keep sensitive message/document content out of notification previews.
- Preserve security/payment notification rules independently of optional marketing preferences.

## Cross-platform acceptance criteria

- Existing routes, API contracts, authentication and user data remain unchanged.
- Desktop and narrow mobile layouts do not overflow horizontally.
- Focus is visible for keyboard users; controls have accessible names.
- Reduced-motion preferences are respected.
- Loading, empty, error, offline and retry states remain understandable.
- Mobile content remains usable with larger text and the software keyboard open.
- Existing chat attachments remain limited and retain their current upload/ready/failed states.
- Web and Android retain equivalent feature capability with native-appropriate navigation.

## Implementation sequence

1. Design foundation and shared workspace framing — merged in PR #168.
2. Tutor and attachment interaction polish — merged in PR #169.
3. Notes library and document detail experience — merged in PR #170.
4. Quiz creation, attempt and results experience — merged in PR #171.
5. Dashboard and planner hierarchy — merged in PR #172.
6. Profile, settings and notification centre — merged in PR #173.
7. Desktop/mobile visual QA, accessibility and regression testing — in progress; see docs/ui-ux/qa-checklist.md.

Each feature phase should be reviewed and tested before moving to the next. No phase should rewrite backend services merely to achieve visual changes.
