# Redirect & Domain Map (`apps/site`)

## Approved Domain Boundaries

- **Public Website (`apps/site`):** `https://gilaniai.site`
- **Authenticated Learning App (`apps/web`):** `https://app.gilaniai.site`

## URL Preservation & Boundaries

| Source URL | Target Destination | Handling | Notes |
| :--- | :--- | :--- | :--- |
| `/` | `https://gilaniai.site/` | Preserved | Static Astro homepage |
| `/about`, `/contact`, `/faq` | `https://gilaniai.site/{about,contact,faq}` | Preserved | Static Astro pages |
| `/privacy`, `/terms`, `/cookies` | `https://gilaniai.site/{privacy,terms,cookies}` | Preserved | Current public legal pages; keep indexable |
| `/legal/*` | `https://gilaniai.site/legal/*` | Preserved | Public legal pages |
| `/login`, `/onboarding` | `https://app.gilaniai.site/login` | Permanent cross-origin redirect (308) | Handled by Vercel Routing Middleware |
| `/app/*`, `/teacher/*`, `/admin/*` | Same path on `app.gilaniai.site` | Permanent cross-origin redirect (308) | Authenticated application routes |
| `/tutor`, `/notes`, `/quizzes`, `/planner`, `/settings`, `/dashboard` | Corresponding `/app/*` route on `app.gilaniai.site` | Permanent cross-origin redirect (308) | Preserve legacy app links without indexing them on the public site |

The routing middleware lives at `apps/site/middleware.ts`, at the Vercel project root beside the site's `package.json`. It preserves query strings and handles both slash and non-slash forms of legacy paths before static-file lookup.

## Indexing Policy

- Public Astro marketing, legal, resource and blog pages remain indexable.
- The authenticated app sends `X-Robots-Tag: noindex, nofollow, noarchive` on every response.
- The app's `robots.txt` allows crawling so search engines can see the noindex response header.
- Do not add authenticated app URLs to the public sitemap.
