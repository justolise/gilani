# Mobile hardening validation plan

This checklist separates checks that run in CI from tests that require real provider configuration, devices, or a staging environment. A successful CI run is not evidence that Supabase can deliver a real OTP or that Android App Links are configured correctly.

## Automated checks

The pull-request workflow should pass all of the following:

- Python API type checks, lint, unit tests, and source compilation.
- PostgreSQL/pgvector migration validation and database/Redis reliability integration tests.
- Web TypeScript checks, lint, rendering tests, and production builds.
- Mobile TypeScript type-check and ESLint.
- Expo Android bundle export smoke check.

The current mobile package does not yet include a dedicated Jest/Vitest component-test runner. Do not treat type-checking, linting, or bundle export as a substitute for runtime UI tests.

## Authentication and onboarding

- [ ] Email OTP delivered to an address outside the Supabase project team.
- [ ] SMS OTP delivered to a controlled Kenyan test number in E.164 format.
- [ ] Numeric OTP template displays the six-digit token, not a magic link.
- [ ] Incorrect, expired, already-used, and rate-limited OTPs show a useful error.
- [ ] Resend cooldown is enforced in the UI and by Supabase.
- [ ] CAPTCHA is verified server-side before enabling public production OTP traffic.
- [ ] Google sign-in succeeds on Android cold start and warm start.
- [ ] Browser cancellation, denied consent, provider error, missing PKCE verifier, expired code, and replayed code are handled.
- [ ] Android App Link association matches the package name and EAS signing-certificate fingerprint.
- [ ] A transient network failure during profile loading preserves the stored session; a definitively revoked session signs out.
- [ ] Concurrent 401 responses share one refresh operation and the original requests retry only once.
- [ ] A client cannot self-assign teacher/admin roles.
- [ ] Onboarding does not silently mark a user as 18+; under-18 accounts remain blocked until verified guardian consent is available.

## Student and teacher workflows

- [ ] Dashboard cards show independent loading, error, and retry states when one endpoint fails.
- [ ] Notes search is debounced and pagination returns all matching results, not only the first page.
- [ ] Quiz answers cannot race and quiz submission cannot be duplicated.
- [ ] Tutor message loading and thread pagination failures provide a retry path.
- [ ] Feedback is not shown as saved when the API request fails.
- [ ] Teacher escalation inspection is limited to an escalation assigned to that teacher (or an authorized admin); ordinary thread ownership checks remain in force.

## Admin workflows

- [ ] Resource upload uses the API's supported route and reports upload/ingestion failures.
- [ ] Admin resource list, publish, archive, and retry-ingestion operations work with pagination.
- [ ] User search filters both the returned page and total count.
- [ ] Subscription plan changes require confirmation and report server errors.
- [ ] Admin payment and quota views do not silently present failed requests as zero values.

## Rendering and WebView security

Test both valid and adversarial content:

- [ ] Valid LaTeX, chemistry notation, tables, callouts, Mermaid, graph, geometry, free-body and circuit specifications render.
- [ ] Invalid diagram JSON shows the original specification or a readable fallback.
- [ ] SVG scripts, event-handler attributes, external references, and unsafe styles are removed.
- [ ] HTML scripts, forms, embedded frames, links, unsupported tags, and event handlers are removed or rendered inert.
- [ ] WebView navigation cannot leave the local document or open arbitrary external origins.
- [ ] Graph expressions reject property access, assignments, constructors, arbitrary identifiers, and function-constructor payloads.
- [ ] Slow or unavailable CDN resources produce a fallback rather than a permanently blank card.

## Payments and notifications

- [ ] Retrying the same M-Pesa initiation after a timeout reuses the same idempotency key.
- [ ] A pending payment can resume status checking without creating a second STK push.
- [ ] Completed, failed, and cancelled payments stop polling and refresh the wallet.
- [ ] Payment status reads are never served from the short-lived generic GET cache.
- [ ] Enabling or rescheduling the GilaniAI revision reminder does not cancel unrelated scheduled notifications.
- [ ] Notification mark-read, delete, and clear failures are surfaced to the user.
- [ ] Support requests require a real reply email rather than a fabricated placeholder.

## Performance and resilience measurements

Record measurements on a lower-end Android device and a constrained mobile connection:

- Cold start to first usable screen.
- Login callback to authenticated workspace.
- Dashboard time to first useful content.
- Tutor first-token latency, stream idle timeout behavior, and memory during a long response.
- Number and duration of API requests on each primary screen.
- Notes/resource list scrolling performance with large result sets.
- Behavior during offline/online transitions and server 429/5xx responses.

Compare results against a baseline before setting release thresholds. Avoid inventing thresholds without device measurements.

## Staging and release gate

The mobile app now requires `EXPO_PUBLIC_API_BASE_URL` at build time and does not silently fall back to the production API. EAS build profiles explicitly select separate `development`, `preview`, and `production` environments. Configure this variable in the EAS dashboard for each environment:

- `development`: local/dev API origin reachable from the developer's device.
- `preview`: isolated staging API origin only.
- `production`: production API origin.

Use `apps/mobile/.env.example` only as a local-development template. Never commit real API origins containing credentials or secrets. The CI Android export uses a non-routable placeholder origin and cannot reach production.

The app runtime version follows `expo.version` via the `appVersion` policy. Increment the app version when native runtime compatibility changes so incompatible OTA updates are not delivered to older binaries.

Do not run the real-provider or payment tests against production accounts. Before release:

1. Provision an isolated staging API/database and Supabase Auth project.
2. Configure staging-only SMTP, SMS, Google OAuth, CAPTCHA, and Android App Links.
3. Use controlled test identities and a payment sandbox.
4. Run the device matrix above, accessibility checks, upload tests, and load tests.
5. Verify rollback and recovery procedures.
6. Promote only after the staging results are reviewed.

Staging infrastructure and provider configuration are intentionally not provisioned by this code change. They require explicit authorization, credentials, and potentially billable resources.
