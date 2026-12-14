const CONSENT_COOKIE = "gilani_consent_v1";
const GTM_ID = "GTM-N29S5QWS";
const CONSENT_MAX_AGE = 60 * 60 * 24 * 180;

declare global {
  interface Window {
    dataLayer?: unknown[];
    __gilaniGtmLoaded?: boolean;
    gtag?: (...args: unknown[]) => void;
  }
}

export function getAnalyticsConsent(): boolean | null {
  if (typeof document === "undefined") return null;
  const entry = document.cookie
    .split("; ")
    .find((part) => part.startsWith(`${CONSENT_COOKIE}=`));
  if (!entry) return null;
  return decodeURIComponent(entry.split("=").slice(1).join("=")) === "analytics";
}

function writeConsentCookie(analytics: boolean): void {
  const secure = window.location.protocol === "https:" ? "; Secure" : "";
  const sharedDomain = (window.location.hostname === "gilaniai.site" || window.location.hostname.endsWith(".gilaniai.site"))
    ? "; Domain=.gilaniai.site"
    : "";
  document.cookie = `${CONSENT_COOKIE}=${analytics ? "analytics" : "necessary"}; Max-Age=${CONSENT_MAX_AGE}; Path=/; SameSite=Lax${secure}${sharedDomain}`;
}

function updateGoogleConsent(analytics: boolean): void {
  if (typeof window === "undefined" || !window.__gilaniGtmLoaded) return;
  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function (...args: unknown[]) {
    window.dataLayer?.push(args);
  };
  window.gtag("consent", "update", {
    analytics_storage: analytics ? "granted" : "denied",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
}

export function loadGoogleTagManager(): void {
  if (typeof window === "undefined" || getAnalyticsConsent() !== true) return;
  if (window.__gilaniGtmLoaded) {
    updateGoogleConsent(true);
    return;
  }

  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function (...args: unknown[]) {
    window.dataLayer?.push(args);
  };
  window.gtag("consent", "default", {
    analytics_storage: "denied",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  window.gtag("consent", "update", {
    analytics_storage: "granted",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  window.dataLayer.push({ "gtm.start": Date.now(), event: "gtm.js" });

  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtm.js?id=${GTM_ID}`;
  document.head.appendChild(script);
  window.__gilaniGtmLoaded = true;
}

export function setAnalyticsConsent(analytics: boolean): void {
  if (typeof window === "undefined") return;
  writeConsentCookie(analytics);
  if (analytics) loadGoogleTagManager();
  else updateGoogleConsent(false);
  window.dispatchEvent(
    new CustomEvent("gilani:analytics-consent-changed", { detail: { analytics } }),
  );
}

export function trackAnalyticsEvent(
  event: string,
  parameters: Record<string, unknown> = {},
): boolean {
  if (getAnalyticsConsent() !== true || typeof window === "undefined") return false;
  loadGoogleTagManager();
  window.dataLayer = window.dataLayer || [];
  window.gtag = window.gtag || function (...args: unknown[]) {
    window.dataLayer?.push(args);
  };
  window.gtag("event", event, parameters);
  return true;
}

const firstTutorMessagesTracked = new Set<string>();

export function trackFirstTutorMessage(userId: string): void {
  if (getAnalyticsConsent() !== true || firstTutorMessagesTracked.has(userId)) return;
  const key = `gilani_first_tutor_message_${userId}`;
  try {
    if (localStorage.getItem(key)) {
      firstTutorMessagesTracked.add(userId);
      return;
    }
  } catch {
    // Continue with in-memory deduplication if browser storage is unavailable.
  }

  if (!trackAnalyticsEvent("first_tutor_message", { method: "chat" })) return;
  firstTutorMessagesTracked.add(userId);
  try {
    localStorage.setItem(key, "1");
  } catch {
    // The event has been sent; in-memory deduplication remains active for this session.
  }
}
