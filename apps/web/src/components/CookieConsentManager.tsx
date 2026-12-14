import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import {
  getAnalyticsConsent,
  loadGoogleTagManager,
  setAnalyticsConsent,
} from "../lib/analytics";

export const CookieConsentManager: React.FC = () => {
  const { user, api } = useAuth();
  const [consent, setConsent] = useState<boolean | null>(() => getAnalyticsConsent());
  const [preferencesOpen, setPreferencesOpen] = useState(false);
  const [analyticsEnabled, setAnalyticsEnabled] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const openPreferences = () => {
      setAnalyticsEnabled(getAnalyticsConsent() === true);
      setPreferencesOpen(true);
    };
    window.addEventListener("gilani:open-cookie-settings", openPreferences);
    return () => window.removeEventListener("gilani:open-cookie-settings", openPreferences);
  }, []);

  useEffect(() => {
    if (consent === true) loadGoogleTagManager();
  }, [consent]);

  useEffect(() => {
    if (!user?.id) return;
    let active = true;

    const syncConsent = async () => {
      try {
        const settings = await api.getSettings();
        if (!active) return;
        const browserConsent = getAnalyticsConsent();

        if (browserConsent === null && settings.consent?.analytics_consent === true) {
          setAnalyticsConsent(true);
          setConsent(true);
          return;
        }

        if (browserConsent !== null) {
          const categories = browserConsent ? ["necessary", "analytics"] : ["necessary"];
          const savedCategories = settings.consent?.cookie_categories ?? ["necessary"];
          const needsSync =
            settings.consent?.analytics_consent !== browserConsent ||
            settings.consent?.cookie_consent !== true ||
            savedCategories.join("|") !== categories.join("|");

          if (needsSync) {
            await api.updateSettings({
              consent: {
                disclaimer_accepted: settings.consent?.disclaimer_accepted ?? false,
                cookie_consent: true,
                cookie_categories: categories,
                analytics_consent: browserConsent,
              },
            });
          }
        }
      } catch {
        // Cookie consent remains stored locally if account settings are unavailable.
      }
    };

    void syncConsent();
    return () => {
      active = false;
    };
  }, [api, user?.id, user?.onboarding_completed]);

  const saveConsent = async (analytics: boolean) => {
    setSaving(true);
    setAnalyticsConsent(analytics);
    setConsent(analytics);
    setPreferencesOpen(false);

    if (user?.id) {
      try {
        const settings = await api.getSettings();
        await api.updateSettings({
          consent: {
            disclaimer_accepted: settings.consent?.disclaimer_accepted ?? false,
            cookie_consent: true,
            cookie_categories: analytics ? ["necessary", "analytics"] : ["necessary"],
            analytics_consent: analytics,
          },
        });
      } catch {
        // The browser preference is still saved; account sync can retry next visit.
      }
    }
    setSaving(false);
  };

  return (
    <>
      {consent === null && (
        <section
          aria-label="Cookie consent"
          className="fixed inset-x-3 bottom-3 z-[100] mx-auto max-w-3xl rounded-2xl border border-border bg-surface p-4 shadow-2xl sm:inset-x-6 sm:bottom-6 sm:p-5"
        >
          <h2 className="text-sm font-semibold text-foreground">Your privacy matters</h2>
          <p className="mt-1 text-xs leading-relaxed text-foreground-muted">
            GilaniAI uses essential storage to keep the app working. With your permission, we
            also use analytics to understand how the service is used and improve it. You can
            change this choice later in Settings. If you are under 18, ask your parent or legal guardian to make this choice.
          </p>
          <div className="mt-4 flex flex-wrap justify-end gap-2">
            <button
              type="button"
              onClick={() => void saveConsent(false)}
              disabled={saving}
              className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-foreground hover:bg-surface-muted disabled:opacity-50"
            >
              Reject optional
            </button>
            <button
              type="button"
              onClick={() => {
                setAnalyticsEnabled(false);
                setPreferencesOpen(true);
              }}
              disabled={saving}
              className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-foreground hover:bg-surface-muted disabled:opacity-50"
            >
              Customize
            </button>
            <button
              type="button"
              onClick={() => void saveConsent(true)}
              disabled={saving}
              className="rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground hover:opacity-90 disabled:opacity-50"
            >
              Accept analytics
            </button>
          </div>
        </section>
      )}

      {consent !== null && !preferencesOpen && (
        <button
          type="button"
          onClick={() => {
            setAnalyticsEnabled(consent);
            setPreferencesOpen(true);
          }}
          className="fixed bottom-3 right-3 z-[90] rounded-full border border-border bg-surface px-3 py-2 text-[11px] font-semibold text-foreground shadow-lg hover:bg-surface-muted"
          aria-label="Open cookie settings"
        >
          Cookie settings
        </button>
      )}

      {preferencesOpen && (
        <div
          className="fixed inset-0 z-[110] flex items-end justify-center bg-black/50 p-3 sm:items-center"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget) setPreferencesOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="cookie-preferences-title"
            className="w-full max-w-lg rounded-2xl border border-border bg-surface p-5 shadow-2xl"
          >
            <h2 id="cookie-preferences-title" className="text-base font-semibold text-foreground">
              Cookie preferences
            </h2>
            <p className="mt-1 text-xs leading-relaxed text-foreground-muted">
              Essential storage is always active because it supports sign-in and core app
              functionality. Optional analytics are off unless you enable them.
            </p>
            <label className="mt-5 flex items-start gap-3 rounded-xl border border-border p-3">
              <input type="checkbox" checked disabled className="mt-0.5 accent-primary" />
              <span className="text-xs">
                <strong className="block text-foreground">Essential</strong>
                <span className="text-foreground-muted">Required for security and app operation.</span>
              </span>
            </label>
            <label className="mt-2 flex items-start gap-3 rounded-xl border border-border p-3">
              <input
                type="checkbox"
                checked={analyticsEnabled}
                onChange={(event) => setAnalyticsEnabled(event.target.checked)}
                className="mt-0.5 accent-primary"
              />
              <span className="text-xs">
                <strong className="block text-foreground">Analytics</strong>
                <span className="text-foreground-muted">
                  Helps us understand usage and improve GilaniAI. It is optional.
                </span>
              </span>
            </label>
            <div className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                onClick={() => setPreferencesOpen(false)}
                className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-foreground"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void saveConsent(analyticsEnabled)}
                disabled={saving}
                className="rounded-lg bg-primary px-3 py-2 text-xs font-semibold text-primary-foreground disabled:opacity-50"
              >
                Save preferences
              </button>
            </div>
          </section>
        </div>
      )}
    </>
  );
};
