# Public Site Test & Verification Plan (`apps/site`)

## 1. Build & Type Checks

- Run `ASTRO_TELEMETRY_DISABLED=1 pnpm --filter site exec astro sync` (content schema & types).
- Run `ASTRO_TELEMETRY_DISABLED=1 pnpm --filter site run build` (static production build + `@astrojs/sitemap`).

## 2. Route & Link Verification

- Confirm all routes render cleanly in `pnpm --filter site run preview`:
  - `/`, `/features`, `/how-it-works`, `/students`, `/educators`, `/pricing`, `/about`, `/contact`, `/faq`, `/404`
  - `/privacy`, `/terms`, `/cookies`, `/legal/acceptable-use`, `/legal/ai-use`, `/legal/payments-refunds`, `/legal/intellectual-property`, `/legal/data-rights`, `/legal/accessibility`
  - `/blog`, `/blog/<slug>`, `/blog/category/<category>`, `/blog/tag/<tag>`, `/blog/author/<author>`, `/rss.xml`
  - `/resources`, `/resources/<slug>`, `/search`
- Verify `draft: true` entries in `src/content/blog/` or `src/content/resources/` are excluded from pages, `/search`, `/rss.xml`, and `sitemap-index.xml`.

## 3. Functional, Accessibility & SEO Checks

- Test mobile drawer open/close and `Escape` key focus return.
- Test `/contact` form validation and `POST /v1/contact` submission with `PUBLIC_API_BASE_URL` set.
- Test `NewsletterForm` on `/blog` against `POST /v1/newsletter/subscribe`.
- Test `/faq` search filter, `/resources` category filter, and `/search` type + keyword filter.
- Run Lighthouse mobile audit on built preview (target: 95+ Performance, 95+ Accessibility, 95+ SEO).
