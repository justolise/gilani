# SEO Strategy (`apps/site`)

- **Canonical Origin:** `https://gilaniai.site` (`astro.config.mjs` `site: "https://gilaniai.site"`).
- **Canonical Path Policy:** Public page URLs use trailing slashes. Astro's `trailingSlash: "always"` and Vercel's `trailingSlash: true` keep generated routes and host redirects aligned. Canonical tags and sitemap entries must use the same format.
- **Per-Page Metadata (`SEOHead.astro`):** Unique `<title>`, `<meta name="description">`, `<link rel="canonical">`, `robots` (`index, follow` on public pages; `noindex, nofollow` on `/404`), Open Graph, and Twitter tags.
- **Structured Data (`src/utils/seo.ts`):**
  - `Organization` & `WebSite` on marketing pages (`MarketingLayout.astro`).
  - `BreadcrumbList` on all nested pages (`Breadcrumbs.astro`); every breadcrumb item includes its canonical URL, including the current page.
  - `BlogPosting` on `/blog/[slug]` articles.
  - Zero fabricated ratings, reviews, or unverified claims.
- **Sitemap & Robots:**
  - `@astrojs/sitemap` generates `/sitemap-index.xml` (excluding `/404`).
  - `public/robots.txt` allows public routes, disallows `/api/`, `/app/`, `/teacher/`, `/admin/`, and declares `Sitemap: https://gilaniai.site/sitemap-index.xml`.
  - `google7c26a136ae5c71ee.html` preserved in `apps/site/public/`.
- **Image Optimization:** Hero and product screenshots stored in `apps/site/src/assets/` and rendered via Astro `<Image />`.
