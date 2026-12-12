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
    "@id": `${SITE_CONFIG.url}/#organization`,
    name: SITE_CONFIG.name,
    url: SITE_CONFIG.url,
    logo: buildCanonicalUrl(SITE_CONFIG.defaultOgImage),
    email: SITE_CONFIG.business.supportEmail,
    sameAs: SITE_CONFIG.socialProfiles.map((profile) => profile.url),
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
    "@id": `${SITE_CONFIG.url}/#website`,
    name: SITE_CONFIG.name,
    url: SITE_CONFIG.url,
    description: SITE_CONFIG.description,
  };
}

export function breadcrumbSchema(items: BreadcrumbItem[], currentPath?: string) {
  return {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: items.map((item, idx) => {
      const itemPath = item.href ?? (idx === items.length - 1 ? currentPath : undefined);
      return {
        "@type": "ListItem",
        position: idx + 1,
        name: item.label,
        ...(itemPath ? { item: buildCanonicalPageUrl(itemPath) } : {}),
      };
    }),
  };
}

export function articleSchema(opts: {
  title: string;
  description: string;
  url: string;
  publishedAt: string;
  updatedAt?: string;
  authorName: string;
  authorUrl?: string;
  imageUrl?: string;
  category?: string;
  keywords?: string[];
}) {
  return {
    "@context": "https://schema.org",
    "@type": "BlogPosting",
    headline: opts.title,
    description: opts.description,
    url: opts.url,
    mainEntityOfPage: {
      "@type": "WebPage",
      "@id": opts.url,
    },
    ...(opts.category ? { articleSection: opts.category } : {}),
    ...(opts.keywords?.length ? { keywords: opts.keywords.join(", ") } : {}),
    datePublished: opts.publishedAt,
    ...(opts.updatedAt ? { dateModified: opts.updatedAt } : {}),
    author: {
      "@type": "Person",
      name: opts.authorName,
      ...(opts.authorUrl ? { url: opts.authorUrl } : {}),
    },
    publisher: {
      "@id": `${SITE_CONFIG.url}/#organization`,
    },
    ...(opts.imageUrl ? { image: opts.imageUrl } : {}),
  };
}

export function learningResourceSchema(opts: {
  title: string;
  description: string;
  url: string;
  category: string;
  educationalLevel: string;
  publishedAt: string;
  updatedAt?: string;
}) {
  return {
    "@context": "https://schema.org",
    "@type": "LearningResource",
    name: opts.title,
    description: opts.description,
    url: opts.url,
    mainEntityOfPage: {
      "@type": "WebPage",
      "@id": opts.url,
    },
    learningResourceType: "Educational resource",
    educationalLevel: opts.educationalLevel,
    about: {
      "@type": "Thing",
      name: opts.category,
    },
    datePublished: opts.publishedAt,
    ...(opts.updatedAt ? { dateModified: opts.updatedAt } : {}),
    isAccessibleForFree: true,
    inLanguage: "en",
    publisher: {
      "@id": `${SITE_CONFIG.url}/#organization`,
    },
  };
}
