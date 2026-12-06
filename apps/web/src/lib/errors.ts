import { ApiClientError } from "../api/client";

const TECHNICAL_PATTERNS = [
  /\bhttp\s*\d{3}\b/i,
  /\btraceback\b/i,
  /\bsql(alchemy)?\b/i,
  /\bpsycopg\b/i,
  /\bpydantic\b/i,
  /\bexception\b/i,
  /\bfailed to fetch\b/i,
  /\bnetworkerror\b/i,
  /\bload failed\b/i,
  /\bsupabase\b/i,
  /\bvalidation error\b/i,
];

/**
 * Convert any thrown error or raw API error into a calm, user-friendly message
 * without exposing HTTP status codes, stack traces, or internal details.
 */
export function getFriendlyErrorMessage(
  err: unknown,
  fallback = "Something went wrong. Please try again.",
): string {
  if (err instanceof ApiClientError) {
    if (err.status === 401) {
      return "Your session has expired. Please sign in again.";
    }
    if (err.status === 403) {
      return "You do not have permission to perform this action.";
    }
    if (err.status === 404) {
      return "The requested item could not be found.";
    }
    if (err.status === 413) {
      return "That file is too large. Please choose a smaller file.";
    }
    if (err.status === 429) {
      return "You have reached your limit or sent too many requests. Please wait a moment and try again.";
    }
    if (err.status >= 500) {
      return "Our servers are temporarily busy. Please try again in a moment.";
    }
    const msg = (err.message || "").trim();
    if (!msg || msg.length > 180 || TECHNICAL_PATTERNS.some((re) => re.test(msg))) {
      return fallback;
    }
    return msg;
  }

  if (err instanceof Error) {
    const msg = (err.message || "").trim();
    if (/failed to fetch|networkerror|load failed|network request failed|timeout/i.test(msg)) {
      return "Unable to reach GilaniAI right now. Please check your connection and try again.";
    }
    if (!msg || msg.length > 180 || TECHNICAL_PATTERNS.some((re) => re.test(msg))) {
      return fallback;
    }
    return msg;
  }

  return fallback;
}
