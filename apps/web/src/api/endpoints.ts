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
  threads: {
    list: "/v1/threads",
    create: "/v1/threads",
    get: (id: string) => `/v1/threads/${id}`,
    update: (id: string) => `/v1/threads/${id}`,
    delete: (id: string) => `/v1/threads/${id}`,
    messages: (threadId: string) => `/v1/threads/${threadId}/messages`,
    feedback: (threadId: string, messageId: string) =>
      `/v1/threads/${threadId}/messages/${messageId}/feedback`,
    escalate: (threadId: string) => `/v1/threads/${threadId}/escalate`,
  },
  chat: {
    sendMessage: (threadId: string) => `/v1/chat/${threadId}/message`,
  },
  notes: {
    upload: "/v1/notes/upload",
    list: "/v1/notes",
    get: (id: string) => `/v1/notes/${id}`,
  },
} as const;
