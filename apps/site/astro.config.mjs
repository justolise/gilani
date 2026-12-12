// @ts-check
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";
import tailwindcss from "@tailwindcss/vite";

// Keep noindexed tag archives, search pages, and transactional endpoints out of the sitemap.
export default defineConfig({
  site: "https://gilaniai.site",
  output: "static",
  trailingSlash: "always",
  integrations: [
    sitemap({
      filter: (page) =>
        !page.includes("/404") &&
        !page.includes("/blog/tag/") &&
        !page.includes("/search") &&
        !page.includes("/newsletter/unsubscribe"),
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
