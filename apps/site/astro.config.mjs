// @ts-check
import { defineConfig } from "astro/config";
import sitemap from "@astrojs/sitemap";
import tailwindcss from "@tailwindcss/vite";

// Keep noindexed tag archives and search pages out of the sitemap.
export default defineConfig({
  site: "https://gilaniai.site",
  output: "static",
  trailingSlash: "always",
  integrations: [
    sitemap({
      filter: (page) =>
        !page.includes("/404") &&
        !page.includes("/blog/tag/") &&
        !page.includes("/search"),
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
