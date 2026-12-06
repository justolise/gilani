import rss from "@astrojs/rss";
import type { APIContext } from "astro";
import { SITE_CONFIG } from "../data/site";
import { getPublishedPosts } from "../utils/content";

export async function GET(context: APIContext) {
  const posts = await getPublishedPosts();
  return rss({
    title: `${SITE_CONFIG.name} Education Blog`,
    description: SITE_CONFIG.description,
    site: context.site ?? SITE_CONFIG.url,
    items: posts.map((post) => ({
      title: post.data.title,
      pubDate: post.data.publishedAt,
      description: post.data.description,
      link: `/blog/${post.id}/`,
    })),
  });
}
