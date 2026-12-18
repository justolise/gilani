import { SITE_CONFIG } from "./site";

export interface FooterColumn {
  heading: string;
  links: { label: string; href: string; external?: boolean }[];
}

export const FOOTER_COLUMNS: FooterColumn[] = [
  {
    heading: "Product",
    links: [
      { label: "Features", href: "/features/" },
      { label: "How It Works", href: "/how-it-works/" },
      { label: "Pricing", href: "/pricing/" },
      { label: "Android App (APK)", href: "/download/" },
      { label: "Get Started", href: SITE_CONFIG.getStartedUrl, external: true },
    ],
  },
  {
    heading: "Learning Pathways",
    links: [
      { label: "CBC & CBE Study Support", href: "/cbc/" },
      { label: "KCSE Revision Support", href: "/kcse/" },
      { label: "IGCSE Study Support", href: "/igcse/" },
      { label: "TVET Study Support", href: "/tvet/" },
      { label: "University Study Support", href: "/university/" },
      { label: "Education Blog", href: "/blog/" },
      { label: "Study Resources", href: "/resources/" },
      { label: "Search", href: "/search/" },
      { label: "FAQs", href: "/faq/" },
    ],
  },
  {
    heading: "Company",
    links: [
      { label: "About", href: "/about/" },
      { label: "For Educators", href: "/educators/" },
      { label: "Contact", href: "/contact/" },
      { label: "RSS Feed", href: "/rss.xml" },
    ],
  },
  {
    heading: "Legal",
    links: [
      { label: "Privacy Policy", href: "/privacy/" },
      { label: "Terms of Service", href: "/terms/" },
      { label: "Cookie Policy", href: "/cookies/" },
      { label: "Acceptable Use", href: "/legal/acceptable-use/" },
      { label: "AI Use & Limitations", href: "/legal/ai-use/" },
    ],
  },
];
