import { SITE_CONFIG } from "../data/site";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

export function buildCanonicalUrl(pathname: string, siteUrl: string = SITE_CONFIG.url): string {
  const base = siteUrl.replace(/\/+$/, "");
  const cleanPath = pathname.startsWith("/") ? pathname : `/${pathname}`;
  if (cleanPath === "/") return `${base}/`;
  return `${base}${cleanPath.replace(/\/+$/, "")}`;
}

export function buildCanonicalPageUrl(
  pathname: string,
  siteUrl: string = SITE_CONFIG.url,
): string {
  const base = siteUrl.replace(/\/+$/, "");
  const cleanPath = pathname.startsWith("/") ? pathname : `/${pathname}`;
  if (cleanPath === "/") return `${base}/`;
  return `${base}${cleanPath.replace(/\/+$/, "")}/`;
}

export function organizationSchema() {
  return {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: SITE_CONFIG.name,
    url: SITE_CONFIG.url,
    logo: buildCanonicalUrl(SITE_CONFIG.defaultOgImage),
    email: SITE_CONFIG.business.supportEmail,
    address: {
      "@type": "PostalAddress",
      addressLocality: "Kahawa Wendani",
      addressRegion: "Nairobi",
      addressCountry: "KE",
    },
  };
}

export function websiteSchema() {
  return {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE_CONFIG.name,
    url: SITE_CONFIG.url,
    description: SITE_CONFIG.description,
  };
}

export function breadcrumbSchema(items: BreadcrumbItem[]) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, idx) => ({
      "@type": "ListItem",
      position: idx + 1,
      name: item.label,
      ...(item.href ? { item: buildCanonicalPageUrl(item.href) } : {}),
    })),
  };
}

export function articleSchema(opts: {
  title: string;
  description: string;
  url: string;
  publishedAt: string;
  updatedAt?: string;
  authorName: string;
  imageUrl?: string;
}) {
  return {
    "@context": "https://schema.org",
    "@type": "BlogPosting",
    headline: opts.title,
    description: opts.description,
    url: opts.url,
    datePublished: opts.publishedAt,
    ...(opts.updatedAt ? { dateModified: opts.updatedAt } : {}),
    author: {
      "@type": "Person",
      name: opts.authorName,
    },
    publisher: {
      "@type": "Organization",
      name: SITE_CONFIG.name,
      logo: {
        "@type": "ImageObject",
        url: buildCanonicalUrl(SITE_CONFIG.defaultOgImage),
      },
    },
    ...(opts.imageUrl ? { image: opts.imageUrl } : {}),
  };
}
