# Public Design Specification (`apps/site`)

- **Design System:** Light-first **Scholarly Hearth** palette (`apps/site/src/styles/tokens.css` & `global.css`), matching `apps/web`:
  - Background: warm parchment (`hsl(38 25% 98%)`)
  - Surface: `#FFFFFF` (`hsl(0 0% 100%)`) & muted surface (`hsl(36 22% 94%)`)
  - Primary Accent: terracotta (`hsl(16 66% 42%)`)
  - Text Ink: `hsl(24 20% 10%)` and muted `hsl(24 12% 38%)`
- **Typography (self-hosted via `@fontsource`):**
  - Headings: `Playfair Display` (`--font-serif`)
  - Body / UI: `Inter` (`--font-sans`)
  - Technical / Code: `JetBrains Mono` (`--font-mono`)
- **Layouts:**
  - `BaseLayout.astro`: Skip link, sticky `Header`, `<main id="main-content">`, 4-column `Footer`.
  - `MarketingLayout.astro`: Injects `Organization` and `WebSite` JSON-LD.
  - `ArticleLayout.astro`: Comfortable `max-w-3xl` reading width, breadcrumbs, metadata bar, `.prose-editorial`.
  - `LegalLayout.astro`: Policy version, effective date, last-updated metadata, `.prose-editorial`.
- **Accessibility (WCAG 2.2 AA target):**
  - Semantic landmarks, `aria-current="page"`, keyboard-accessible mobile drawer (`Escape` closes and returns focus), visible `:focus-visible` outlines, and `prefers-reduced-motion` support.
