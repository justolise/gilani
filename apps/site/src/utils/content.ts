import { getCollection, type CollectionEntry } from "astro:content";

export type BlogPost = CollectionEntry<"blog">;
export type AuthorEntry = CollectionEntry<"authors">;
export type ResourceEntry = CollectionEntry<"resources">;

export function slugifyTerm(value: string): string {
  return value
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

export function estimateReadingTime(markdownBody: string | undefined): string {
  if (!markdownBody) return "2 min read";
  const words = markdownBody.trim().split(/\s+/).filter(Boolean).length;
  const minutes = Math.max(1, Math.ceil(words / 200));
  return `${minutes} min read`;
}

export function formatEditorialDate(date: Date): string {
  return date.toLocaleDateString("en-KE", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });
}

export async function getPublishedPosts(): Promise<BlogPost[]> {
  const posts = await getCollection("blog", ({ data }) => !data.draft);
  return posts.sort((a, b) => b.data.publishedAt.getTime() - a.data.publishedAt.getTime());
}

export async function getAuthorsMap(): Promise<Map<string, AuthorEntry>> {
  const authors = await getCollection("authors");
  return new Map(authors.map((a) => [a.id, a]));
}

export async function getPublishedResources(): Promise<ResourceEntry[]> {
  const items = await getCollection("resources", ({ data }) => !data.draft);
  return items.sort((a, b) => b.data.publishedAt.getTime() - a.data.publishedAt.getTime());
}
