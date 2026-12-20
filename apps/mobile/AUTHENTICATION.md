# Mobile authentication setup and verification

This guide covers the external settings required by the mobile authentication flow. The application code cannot configure a Supabase project's email sender or Google OAuth credentials.

## Google OAuth

1. Enable Google under Supabase Dashboard → Authentication → Providers.
2. Configure the Google OAuth client ID and client secret in Supabase.
3. Add the website callback URL to Supabase Authentication → URL Configuration → Redirect URLs:
   - `https://gilaniai.site/callback`
   - `https://gilaniai.site/auth/callback` for the web application
   - Add the exact local web callback URL used by developers when testing locally.
4. Ensure the API's `SITE_URL`, `APP_URL`, and `ALLOWED_ORIGINS` include the real production origins. The API rejects untrusted OAuth redirect targets.
5. Keep the Android application scheme `com.gilaniai.app` registered in the Expo app configuration. Test the callback in an installed development/EAS build, not only Expo Go.
6. Confirm that `https://gilaniai.site/callback` is deployed. It must forward the OAuth query and fragment unchanged to `com.gilaniai.app://callback`.
7. Native sign-in requests PKCE S256 through `POST /v1/auth/google/start`. The API stores the verifier in Redis for five minutes and returns a separate flow secret to the app; the app keeps that secret in SecureStore. The callback contains only the authorization code and state. The app checks the state and exchanges the code through `POST /v1/auth/google/exchange`; do not change this to return access tokens in the callback URL.

Test both a warm app (already running) and a cold app (fully closed before OAuth completes).

## Email OTP delivery

Supabase chooses the email template based on account state. New or unconfirmed email accounts use the **Confirm sign up** template; confirmed accounts use the **Magic link or OTP** template.

For the app's six-digit code entry screen to work:

1. In Supabase Dashboard → Authentication → Email Templates, edit **Confirm sign up** and **Magic link**.
2. Include the `{{ .Token }}` variable in both templates. Do not rely only on `{{ .ConfirmationURL }}`, which sends a clickable link instead of a code.
3. Configure a production custom SMTP provider under Authentication settings. Supabase's built-in email sender is restricted to authorized team addresses and has a very low sending limit; it is not suitable for general learner sign-in.
4. Verify the sender domain and SPF/DKIM records with the SMTP provider. Disable click tracking for authentication email.
5. Keep the OTP resend cooldown aligned with Supabase's per-user send limit (60 seconds by default).

If Supabase accepts an OTP request but the message does not arrive, check Supabase Auth logs, the SMTP provider's delivery/bounce logs, spam filtering, and the two email templates above. A successful API response means the provider accepted the request; it does not prove that the recipient's mailbox received the message.

## SMS OTP

Configure a production SMS provider in Supabase Auth and verify that the sender ID/number is approved for the target countries. The app sends phone numbers in E.164 format (Kenyan numbers are normalized to `+254...`).

## Session checks

After configuring the provider settings, verify:

- Email OTP sign-in returns both access and refresh tokens.
- Google OAuth returns a code and matching state to the Android app on both warm and cold starts.
- The app validates the state, and the API exchanges the code with the server-held PKCE verifier exactly once.
- The app persists the returned refresh token and the in-progress flow secret in SecureStore.
- An expired access token is refreshed once and the original API request is retried.
- A revoked/expired refresh token clears the local session and returns the user to sign-in.
- Logout clears both access and refresh tokens.
- A user cannot choose teacher/admin privileges during self-service onboarding.
- Under-18 onboarding requires guardian consent details; age confirmation is never silently defaulted by the API.
