# Public Route Map (`apps/site`)

**Canonical Public Origin:** `https://gilaniai.site`  
**Authenticated App Origin:** `https://app.gilaniai.site`

| Old URL (`src/routes/`) | New Astro Route (`apps/site/src/pages/`) | Action                                                    | SEO / Redirect Requirement                                             | Status   |
| :---------------------- | :--------------------------------------- | :-------------------------------------------------------- | :--------------------------------------------------------------------- | :------- |
| `/`                     | `index.astro`                            | Migrated & modernized (10-section homepage)               | Canonical `https://gilaniai.site/`, `Organization` + `WebSite` JSON-LD | Migrated |
| `/about`                | `about.astro`                            | Migrated & updated for all education levels               | Canonical `/about`                                                     | Migrated |
| `/contact`              | `contact.astro`                          | Migrated & wired to `POST /v1/contact`                    | Canonical `/contact`                                                   | Migrated |
| `/faq`                  | `faq.astro`                              | Migrated with categories & live search                    | Canonical `/faq`                                                       | Migrated |
| `/privacy`              | `privacy.astro`                          | Migrated & updated (`Olise Studios`, 18+, 30-day backup)  | Preserved at `/privacy`                                                | Migrated |
| `/terms`                | `terms.astro`                            | Migrated & updated (`Olise Studios`, Kenya governing law) | Preserved at `/terms`                                                  | Migrated |
| `/cookies`              | `cookies.astro`                          | Migrated & aligned to actual `localStorage` keys          | Preserved at `/cookies`                                                | Migrated |
| —                       | `features.astro`                         | Created new                                               | Canonical `/features`                                                  | Improved |
| —                       | `how-it-works.astro`                     | Created new                                               | Canonical `/how-it-works`                                              | Improved |
| —                       | `students.astro`                         | Created new                                               | Canonical `/students`                                                  | Improved |
| —                       | `educators.astro`                        | Created new                                               | Canonical `/educators`                                                 | Improved |
| —                       | `pricing.astro`                          | Created new (`Free`, `Pro`, M-Pesa top-ups)               | Canonical `/pricing`, links to `app.gilaniai.site/app/billing`         | Improved |
| —                       | `legal/acceptable-use.astro`             | Created new                                               | Canonical `/legal/acceptable-use`                                      | Improved |
| —                       | `legal/ai-use.astro`                     | Created new                                               | Canonical `/legal/ai-use`                                              | Improved |
| —                       | `legal/payments-refunds.astro`           | Created new (non-expiring, non-refundable tokens)         | Canonical `/legal/payments-refunds`                                    | Improved |
| —                       | `legal/intellectual-property.astro`      | Created new                                               | Canonical `/legal/intellectual-property`                               | Improved |
| —                       | `legal/data-rights.astro`                | Created new (JSON export, OTP deletion, 30-day backup)    | Canonical `/legal/data-rights`                                         | Improved |
| —                       | `legal/accessibility.astro`              | Created new                                               | Canonical `/legal/accessibility`                                       | Improved |
| —                       | `blog/index.astro`                       | Created new                                               | Canonical `/blog` + Newsletter signup                                  | Improved |
| —                       | `blog/[slug].astro`                      | Created new                                               | `BlogPosting` JSON-LD + TOC + Share                                    | Improved |
| —                       | `blog/category/[category].astro`         | Created new                                               | Category archive                                                       | Improved |
| —                       | `blog/tag/[tag].astro`                   | Created new                                               | Tag archive                                                            | Improved |
| —                       | `blog/author/[author].astro`             | Created new                                               | Author archive                                                         | Improved |
| —                       | `resources/index.astro`                  | Created new                                               | Filterable study guides + download support                             | Improved |
| —                       | `resources/[slug].astro`                 | Created new                                               | Guide detail + Download CTA                                            | Improved |
| —                       | `search.astro`                           | Created new                                               | Static index (Articles, Resources, FAQs only)                          | Improved |
| —                       | `rss.xml.ts`                             | Created new                                               | RSS 2.0 feed (excludes `draft: true`)                                  | Improved |
| —                       | `404.astro`                              | Created new                                               | `noindex, nofollow`                                                    | Improved |
