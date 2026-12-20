# Mobile authentication operations checklist

This checklist covers provider-side work that cannot be completed by changing application code alone.

## Email OTP

- Configure a production custom SMTP provider in Supabase Auth. The built-in SMTP service is intended for limited testing and is not a production delivery service.
- Configure a verified sender domain and its SPF/DKIM records with the chosen email provider.
- Use the numeric OTP variable `{{ .Token }}` in the Supabase email template. A template using `{{ .ConfirmationURL }}` sends a confirmation link instead of the six-digit code expected by the app.
- Test delivery to an address outside the Supabase project team and inspect Supabase Auth logs and the SMTP provider's delivery/bounce logs.

## SMS OTP

- Configure the SMS provider in Supabase Auth, including the sender identity and supported destination countries.
- Use E.164 phone numbers (for Kenya, for example, `+2547...`).
- A Render environment variable for Africa's Talking does not automatically make Supabase Auth use Africa's Talking. Use a Supabase-supported SMS provider or an explicitly configured Auth SMS Hook.
- Test with a controlled Kenyan phone number and inspect Supabase Auth logs and the SMS provider's delivery reports.

## Rate limits and abuse protection

- Keep Supabase Auth's resend and IP-based rate limits enabled; tune them only after observing real traffic and provider quotas.
- Add a supported CAPTCHA challenge to the app and verify it server-side before enabling production OTP traffic. CAPTCHA is not yet wired into this client flow.
- If forwarding the originating IP to Supabase with `Sb-Forwarded-For`, first confirm the backend's Supabase key is an appropriate service-role key and that the proxy chain is trusted. Do not forward arbitrary client-supplied IP headers.

## Google OAuth and Android App Links

- Enable Google as a Supabase Auth provider and configure the Google Cloud OAuth client with the callback URI shown by the Supabase project.
- Add the exact app callback `https://gilaniai.site/callback` to Supabase's allowed redirect URLs.
- Verify `https://gilaniai.site/.well-known/assetlinks.json` contains Android package `com.gilaniai.app` and the SHA-256 fingerprint of the signing certificate used by the distributed EAS build.
- Test Android cold start, warm start, browser cancellation, denied consent, expired/used authorization codes, and poor connectivity.
- Confirm the iOS associated-domain setup separately before treating iOS universal links as verified.

## Under-18 accounts

Onboarding currently requires an explicit 18+ declaration. Accounts for people under 18 are blocked until a genuine guardian-consent verification workflow is implemented. A client checkbox or a user-entered guardian email is not proof of guardian consent.

## Release gate

Complete these checks in an isolated staging project before enabling the flow for production users. Do not use production user accounts or send unsolicited OTP messages during validation.
