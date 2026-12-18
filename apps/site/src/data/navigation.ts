import { SITE_CONFIG } from "./site";

export interface NavLink {
  label: string;
  href: string;
}

export const MAIN_NAV_LINKS: NavLink[] = [
  { label: "Home", href: "/" },
  { label: "Features", href: "/features/" },
  { label: "How It Works", href: "/how-it-works/" },
  { label: "For Students", href: "/students/" },
  { label: "For Educators", href: "/educators/" },
  { label: "Resources", href: "/resources/" },
  { label: "Pricing", href: "/pricing/" },
  { label: "Android App", href: "/download/" },
  { label: "About", href: "/about/" },
];

export const HEADER_ACTIONS = {
  signIn: { label: "Sign In", href: SITE_CONFIG.loginUrl },
  getStarted: { label: "Get Started", href: SITE_CONFIG.getStartedUrl },
} as const;
