// @ts-check
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";
import tailwindcss from "@tailwindcss/vite";

// @astrojs/sitemap does not inspect page-level robots metadata.
// Keep noindexed search and taxonomy pages out of the sitemap.
export default defineConfig({
  site: "https://gilaniai.site",
  output: "static",
  integrations: [
    sitemap({
      filter: (page) =>
        !page.includes("/404") &&
        !page.includes("/blog/category/") &&
        !page.includes("/blog/tag/") &&
        !/\/search\/?$/.test(page),
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
