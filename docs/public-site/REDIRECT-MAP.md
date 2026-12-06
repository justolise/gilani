# Redirect & Domain Map (`apps/site`)

## Approved Domain Boundaries

- **Public Website (`apps/site`):** `https://gilaniai.site`
- **Authenticated Learning App (`apps/web`):** `https://app.gilaniai.site`

## URL Preservation & Boundaries

| Source URL                                               | Target Destination                              | Handling                                   | Notes                                                            |
| :------------------------------------------------------- | :---------------------------------------------- | :----------------------------------------- | :--------------------------------------------------------------- |
| `/`                                                      | `https://gilaniai.site/`                        | Preserved                                  | Static Astro homepage                                            |
| `/about`, `/contact`, `/faq`                             | `https://gilaniai.site/{about,contact,faq}`     | Preserved                                  | Static Astro pages                                               |
| `/privacy`, `/terms`, `/cookies`                         | `https://gilaniai.site/{privacy,terms,cookies}` | Preserved                                  | Kept at root URLs (not moved under `/legal/`)                    |
| `/legal/*`                                               | `https://gilaniai.site/legal/*`                 | New canonical routes                       | Acceptable Use, AI Use, Payments, IP, Data Rights, Accessibility |
| `/login`, `/onboarding`                                  | `https://app.gilaniai.site/login`               | Cross-origin link / 301 at edge on cutover | Authenticated app boundary                                       |
| `/app/*`, `/teacher/*`, `/admin/*`                       | `https://app.gilaniai.site/*`                   | Authenticated app only                     | Disallowed in `robots.txt` on `gilaniai.site`                    |
| `/tutor`, `/notes`, `/quizzes`, `/planner`, `/dashboard` | `https://app.gilaniai.site/app/*`               | Handled by `apps/web` redirects            | Do not recreate in `apps/site`                                   |
