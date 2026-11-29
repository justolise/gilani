/**
 * Centralized API endpoint registry for apps/web.
 *
 * All backend endpoint paths live in this single file for easy management,
 * auditing, and refactoring across the web application.
 * Base URL is never hardcoded here — it is resolved from VITE_API_BASE_URL.
 */
export const API_ENDPOINTS = {
  health: {
    liveness: "/healthz",
    readiness: "/readyz",
  },
  identity: {
    me: "/v1/me",
  },
} as const;
