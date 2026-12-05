/**
 * Centralized Application Configuration & Environment Variables
 *
 * All external endpoints, API bases, and app settings are derived
 * strictly from import.meta.env without scattered hardcoded fallbacks.
 */

function requireEnv(value: string | undefined, key: string): string {
  if (!value) {
    // In dev / build mode, provide sensible default if not set in local shell
    if (import.meta.env.DEV) {
      return "http://127.0.0.1:8000";
    }
    throw new Error(`Missing required environment variable: ${key}`);
  }
  return value.replace(/\/+$/, "");
}

export const ENV = {
  API_BASE_URL: requireEnv(import.meta.env.VITE_API_BASE_URL, "VITE_API_BASE_URL"),
  APP_NAME: import.meta.env.VITE_APP_NAME || "GilaniAI",
  APP_ENV: import.meta.env.MODE || "development",
  IS_PROD: import.meta.env.PROD,
  IS_DEV: import.meta.env.DEV,
} as const;
