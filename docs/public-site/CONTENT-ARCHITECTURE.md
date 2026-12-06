# Content Architecture (`apps/site`)

## 1. Astro Content Collections (`apps/site/src/content.config.ts`)

| Collection  | Directory                | Format         | Key Fields                                                                                                                                                                       |
| :---------- | :----------------------- | :------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `authors`   | `src/content/authors/`   | `.json`        | `name`, `role`, `bio`, `avatar?`                                                                                                                                                 |
| `blog`      | `src/content/blog/`      | `.md` / `.mdx` | `title`, `description`, `publishedAt`, `updatedAt?`, `author`, `category`, `tags`, `featuredImage?`, `imageAlt?`, `featured`, `draft`, `sources`, `seoTitle?`, `seoDescription?` |
| `resources` | `src/content/resources/` | `.md` / `.mdx` | `title`, `description`, `category`, `level`, `publishedAt`, `updatedAt?`, `downloadUrl?`, `fileLabel?`, `draft`                                                                  |

## 2. Draft & Publishing Rules

- Any `blog` or `resources` entry with `draft: true` is filtered out by `getPublishedPosts()` and `getPublishedResources()`, excluding it from `/blog`, `/resources`, `/search`, `/rss.xml`, and static routes.
- No private or authenticated user data from `apps/api` or `apps/web` is ever indexed in `apps/site`.

## 3. Downloadable Public Resources

- Place approved, licensed, or GilaniAI-owned files in `apps/site/public/downloads/<filename>.pdf`.
- Set `downloadUrl: "/downloads/<filename>.pdf"` and `fileLabel: "Download PDF"` in the resource's frontmatter.

## 4. Git-Backed Visual CMS (Pages CMS)

- Configured at repository root in [`.pages.yml`](../../.pages.yml) with zero runtime dependencies or backend changes.
- **Admin Workflow:**
  1. Sign in at `https://app.pagescms.org` using a GitHub account with write access to the repository.
  2. Open the **Education Blog**, **Study Resources & Downloads**, or **Authors** collections.
  3. Upload blog images to `apps/site/public/images/` and downloadable PDFs/docs to `apps/site/public/downloads/` directly from the editor.
  4. Toggle **Draft** off and click **Save**—Pages CMS commits directly to Git and triggers the static `apps/site` redeploy automatically.
