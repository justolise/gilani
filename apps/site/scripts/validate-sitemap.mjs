import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";

const siteRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const distDir = path.join(siteRoot, "dist");
const blogDir = path.join(siteRoot, "src", "content", "blog");
const sitemapIndexPath = path.join(distDir, "sitemap-index.xml");
const vercelConfigPath = path.join(siteRoot, "vercel.json");
const tagArchivePath = path.join(siteRoot, "src", "pages", "blog", "tag", "[tag].astro");
const siteOrigin = "https://gilaniai.site";

function getLocs(xml) {
  return [...xml.matchAll(/<loc>\s*([^<]+?)\s*<\/loc>/g)].map((match) =>
    match[1].trim().replaceAll("&amp;", "&"),
  );
}

async function getMarkdownFiles(directory) {
  const entries = await readdir(directory, { withFileTypes: true });
  const files = [];
  for (const entry of entries) {
    const fullPath = path.join(directory, entry.name);
    if (entry.isDirectory()) {
      files.push(...(await getMarkdownFiles(fullPath)));
    } else if (/\.mdx?$/.test(entry.name)) {
      files.push(fullPath);
    }
  }
  return files;
}

function isDraft(frontmatter) {
  const match = frontmatter.match(/^draft:\s*(true|false)\s*(?:#.*)?$/m);
  return match?.[1] === "true";
}

async function main() {
  const vercelConfig = JSON.parse(await readFile(vercelConfigPath, "utf8"));
  const loginRedirects = (vercelConfig.redirects ?? []).filter(
    (redirect) => redirect.destination === "https://app.gilaniai.site/login" && redirect.permanent === true,
  );
  const coveredLoginPaths = new Set(loginRedirects.map((redirect) => redirect.source));
  if (!coveredLoginPaths.has("/login") || !coveredLoginPaths.has("/login/")) {
    throw new Error("Vercel must permanently redirect both /login and /login/ to https://app.gilaniai.site/login.");
  }

  const tagArchiveSource = await readFile(tagArchivePath, "utf8");
  if (!/noindex/.test(tagArchiveSource)) {
    throw new Error("Dynamic blog tag archives must remain noindex.");
  }

  let indexXml;
  try {
    indexXml = await readFile(sitemapIndexPath, "utf8");
  } catch {
    throw new Error("Missing dist/sitemap-index.xml. The Astro sitemap integration did not generate its index.");
  }

  const sitemapLocations = getLocs(indexXml);
  if (sitemapLocations.length === 0) {
    throw new Error("The sitemap index contains no sitemap locations.");
  }

  const sitemapUrls = [];
  for (const location of sitemapLocations) {
    const sitemapUrl = new URL(location);
    const relativePath = decodeURIComponent(sitemapUrl.pathname).replace(/^\//, "");
    const sitemapPath = path.resolve(distDir, relativePath);
    if (!sitemapPath.startsWith(distDir + path.sep)) {
      throw new Error(`Unexpected sitemap path outside dist/: ${location}`);
    }
    const xml = await readFile(sitemapPath, "utf8");
    sitemapUrls.push(...getLocs(xml));
  }

  const indexedUrls = new Set(sitemapUrls);
  const markdownFiles = await getMarkdownFiles(blogDir);
  const publishedRoutes = [];
  const draftRoutes = [];

  for (const file of markdownFiles) {
    const source = await readFile(file, "utf8");
    const frontmatterMatch = source.match(/^---\s*\r?\n([\s\S]*?)\r?\n---/);
    if (!frontmatterMatch) {
      throw new Error(`Blog content is missing valid YAML frontmatter: ${path.relative(blogDir, file)}`);
    }

    const relativeId = path.relative(blogDir, file).replace(/\.mdx?$/, "").split(path.sep).join("/");
    const route = `${siteOrigin}/blog/${relativeId}/`;
    (isDraft(frontmatterMatch[1]) ? draftRoutes : publishedRoutes).push(route);
  }

  const missingPublished = publishedRoutes.filter((route) => !indexedUrls.has(route));
  const includedDrafts = draftRoutes.filter((route) => indexedUrls.has(route));
  const leakedExcludedRoutes = sitemapUrls.filter((url) =>
    /\/blog\/tag\/|\/search(?:\/|$)|\/404(?:\/|$)|\/newsletter\/unsubscribe/.test(new URL(url).pathname),
  );

  const legacyTagRedirects = (vercelConfig.redirects ?? []).filter((redirect) =>
    redirect.source.startsWith("/blog/tag/"),
  );

  if (missingPublished.length || includedDrafts.length || leakedExcludedRoutes.length || legacyTagRedirects.length) {
    const problems = [];
    if (missingPublished.length) problems.push(`Published blog pages missing from sitemap:\n- ${missingPublished.join("\n- ")}`);
    if (includedDrafts.length) problems.push(`Draft blog pages unexpectedly included in sitemap:\n- ${includedDrafts.join("\n- ")}`);
    if (leakedExcludedRoutes.length) problems.push(`Intentionally excluded routes found in sitemap:\n- ${leakedExcludedRoutes.join("\n- ")}`);
    if (legacyTagRedirects.length) problems.push("Legacy blog tag URLs must remain genuine 404s; do not redirect removed archives to unrelated destinations.");
    throw new Error(problems.join("\n\n"));
  }

  console.log(`Sitemap validation passed: ${publishedRoutes.length} published blog article(s) included; ${draftRoutes.length} draft article(s) excluded; ${sitemapUrls.length} total URL(s) checked.`);
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error);
  process.exitCode = 1;
});
