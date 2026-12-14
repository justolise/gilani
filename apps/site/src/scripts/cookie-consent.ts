const CONSENT_COOKIE = "gilani_consent_v1";
const GTM_ID = "GTM-N29S5QWS";
const MAX_AGE = 60 * 60 * 24 * 180;

type ConsentWindow = Window & {
  dataLayer?: unknown[];
  __gilaniGtmLoaded?: boolean;
  gtag?: (...args: unknown[]) => void;
};

function getConsent(): boolean | null {
  const entry = document.cookie.split("; ").find((part) => part.startsWith(`${CONSENT_COOKIE}=`));
  if (!entry) return null;
  return decodeURIComponent(entry.split("=").slice(1).join("=")) === "analytics";
}

function loadGtm(): void {
  const w = window as ConsentWindow;
  if (getConsent() !== true) return;
  if (w.__gilaniGtmLoaded) {
    w.gtag?.("consent", "update", {
      analytics_storage: "granted",
      ad_storage: "denied",
      ad_user_data: "denied",
      ad_personalization: "denied",
    });
    return;
  }
  w.dataLayer = w.dataLayer || [];
  w.gtag = w.gtag || function () {
    w.dataLayer?.push(arguments);
  };
  w.gtag("consent", "default", {
    analytics_storage: "denied",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  w.gtag("consent", "update", {
    analytics_storage: "granted",
    ad_storage: "denied",
    ad_user_data: "denied",
    ad_personalization: "denied",
  });
  w.dataLayer.push({ "gtm.start": Date.now(), event: "gtm.js" });
  const script = document.createElement("script");
  script.async = true;
  script.src = `https://www.googletagmanager.com/gtm.js?id=${GTM_ID}`;
  document.head.appendChild(script);
  w.__gilaniGtmLoaded = true;
}

function saveConsent(analytics: boolean): void {
  const secure = location.protocol === "https:" ? "; Secure" : "";
  const domain = (location.hostname === "gilaniai.site" || location.hostname.endsWith(".gilaniai.site")) ? "; Domain=.gilaniai.site" : "";
  document.cookie = `${CONSENT_COOKIE}=${analytics ? "analytics" : "necessary"}; Max-Age=${MAX_AGE}; Path=/; SameSite=Lax${secure}${domain}`;
  if (analytics) loadGtm();
  else {
    const w = window as ConsentWindow;
    if (w.__gilaniGtmLoaded && w.gtag) {
      w.gtag("consent", "update", {
        analytics_storage: "denied",
        ad_storage: "denied",
        ad_user_data: "denied",
        ad_personalization: "denied",
      });
    }
  }
}

const banner = document.getElementById("cookie-consent-banner");
const preferences = document.getElementById("cookie-preferences");
const analyticsToggle = document.getElementById("cookie-analytics-toggle") as HTMLInputElement | null;
const showPreferences = () => {
  if (analyticsToggle) analyticsToggle.checked = getConsent() === true;
  if (banner) banner.hidden = true;
  if (preferences) preferences.hidden = false;
};
const hidePreferences = () => {
  if (preferences) preferences.hidden = true;
  if (banner && getConsent() === null) banner.hidden = false;
};

document.getElementById("cookie-accept")?.addEventListener("click", () => {
  saveConsent(true);
  if (banner) banner.hidden = true;
});
document.getElementById("cookie-reject")?.addEventListener("click", () => {
  saveConsent(false);
  if (banner) banner.hidden = true;
});
document.getElementById("cookie-customize")?.addEventListener("click", showPreferences);
document.getElementById("cookie-preferences-open")?.addEventListener("click", showPreferences);
document.getElementById("cookie-preferences-close")?.addEventListener("click", hidePreferences);
document.getElementById("cookie-preferences-save")?.addEventListener("click", () => {
  saveConsent(analyticsToggle?.checked === true);
  if (preferences) preferences.hidden = true;
});

const existingConsent = getConsent();
if (existingConsent === true) loadGtm();
if (existingConsent === null && banner) banner.hidden = false;
