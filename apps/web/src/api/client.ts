import { API_ENDPOINTS } from "./endpoints";
import type { components } from "./schema";

// ─── Re-exported schema types ───────────────────────────────────────────────
export type MeResponse = components["schemas"]["MeResponse"];
export type MeUpdateRequest = components["schemas"]["MeUpdateRequest"];
export type ThreadResponse = components["schemas"]["ThreadResponse"];
export type ThreadListResponse = components["schemas"]["ThreadListResponse"];
export type CreateThreadRequest = components["schemas"]["CreateThreadRequest"];
export type UpdateThreadRequest = components["schemas"]["UpdateThreadRequest"];
export type MessageResponse = components["schemas"]["MessageResponse"];
export type MessageListResponse = components["schemas"]["MessageListResponse"];
export type SendMessageRequest = components["schemas"]["SendMessageRequest"];
export type FeedbackRequest = components["schemas"]["FeedbackRequest"];
export type FeedbackResponse = components["schemas"]["FeedbackResponse"];
export type EscalationRequest = components["schemas"]["EscalationRequest"];
export type EscalationResponse = components["schemas"]["EscalationResponse"];
export type NoteResponse = components["schemas"]["NoteResponse"];
export type NoteListResponse = components["schemas"]["NoteListResponse"];
export type NoteUploadResponse = components["schemas"]["NoteUploadResponse"];

// ─── Error types ────────────────────────────────────────────────────────────

export interface ApiErrorDetail {
  code: string;
  message: string;
  request_id?: string;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly requestId?: string;

  constructor(status: number, detail: ApiErrorDetail) {
    super(detail.message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = detail.code;
    this.requestId = detail.request_id;
  }
}

// ─── SSE streaming types ─────────────────────────────────────────────────────

export type SseDeltaChunk = { type: "text-delta"; textDelta: string };
export type SseAnnotationChunk = {
  type: "message-annotations";
  annotations: { messageId: string }[];
};
export type SseErrorChunk = { type: "error"; error: string };
export type SseChunk = SseDeltaChunk | SseAnnotationChunk | SseErrorChunk;

export interface StreamCallbacks {
  onChunk: (text: string) => void;
  onMessageId?: (id: string) => void;
  onError?: (message: string) => void;
  onDone?: () => void;
}

// ─── Client setup ────────────────────────────────────────────────────────────

function resolveBaseUrl(explicitBaseUrl?: string): string {
  const baseUrl = explicitBaseUrl ?? import.meta.env.VITE_API_BASE_URL;
  if (!baseUrl) {
    throw new Error("VITE_API_BASE_URL environment variable is required.");
  }
  return baseUrl.replace(/\/+$/, "");
}

export interface ApiClientOptions {
  baseUrl?: string;
  getAccessToken: () => Promise<string | null> | string | null;
}

// ─── GilaniApiClient ─────────────────────────────────────────────────────────

export class GilaniApiClient {
  private readonly baseUrl: string;
  private readonly getAccessToken: () => Promise<string | null> | string | null;

  constructor(options: ApiClientOptions) {
    this.baseUrl = resolveBaseUrl(options.baseUrl);
    this.getAccessToken = options.getAccessToken;
  }

  private async authHeaders(): Promise<Headers> {
    const token = await this.getAccessToken();
    const headers = new Headers({ Accept: "application/json" });
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return headers;
  }

  private async request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = await this.authHeaders();
    if (init.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      let detail: ApiErrorDetail = {
        code: "HTTP_ERROR",
        message: `Request failed with status ${response.status}`,
      };
      try {
        const body = (await response.json()) as { error?: ApiErrorDetail };
        if (body?.error) detail = body.error;
      } catch {
        // Non-JSON error response; keep fallback.
      }
      throw new ApiClientError(response.status, detail);
    }
    return (await response.json()) as T;
  }

  // ── Identity ──────────────────────────────────────────────────────────────

  getMe(): Promise<MeResponse> {
    return this.request<MeResponse>(API_ENDPOINTS.identity.me, { method: "GET" });
  }

  updateMe(payload: MeUpdateRequest): Promise<MeResponse> {
    return this.request<MeResponse>(API_ENDPOINTS.identity.me, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  // ── Threads ───────────────────────────────────────────────────────────────

  listThreads(): Promise<ThreadListResponse> {
    return this.request<ThreadListResponse>(API_ENDPOINTS.threads.list, { method: "GET" });
  }

  createThread(payload: CreateThreadRequest): Promise<ThreadResponse> {
    return this.request<ThreadResponse>(API_ENDPOINTS.threads.create, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getThread(threadId: string): Promise<ThreadResponse> {
    return this.request<ThreadResponse>(API_ENDPOINTS.threads.get(threadId), { method: "GET" });
  }

  updateThread(threadId: string, payload: UpdateThreadRequest): Promise<ThreadResponse> {
    return this.request<ThreadResponse>(API_ENDPOINTS.threads.update(threadId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  async deleteThread(threadId: string): Promise<void> {
    const headers = await this.authHeaders();
    await fetch(`${this.baseUrl}${API_ENDPOINTS.threads.delete(threadId)}`, {
      method: "DELETE",
      headers,
    });
  }

  // ── Messages ──────────────────────────────────────────────────────────────

  listMessages(threadId: string): Promise<MessageListResponse> {
    return this.request<MessageListResponse>(API_ENDPOINTS.threads.messages(threadId), {
      method: "GET",
    });
  }

  // ── Feedback & Escalation ─────────────────────────────────────────────────

  submitFeedback(
    threadId: string,
    messageId: string,
    payload: FeedbackRequest,
  ): Promise<FeedbackResponse> {
    return this.request<FeedbackResponse>(API_ENDPOINTS.threads.feedback(threadId, messageId), {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  escalateThread(threadId: string, payload: EscalationRequest): Promise<EscalationResponse> {
    return this.request<EscalationResponse>(API_ENDPOINTS.threads.escalate(threadId), {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  // ── Notes ─────────────────────────────────────────────────────────────────

  async uploadNote(file: File): Promise<NoteUploadResponse> {
    const headers = await this.authHeaders();
    // Do not set Content-Type header so the browser sets the multipart boundary automatically
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${this.baseUrl}${API_ENDPOINTS.notes.upload}`, {
      method: "POST",
      headers,
      body: formData,
    });

    if (!response.ok) {
      let detail: ApiErrorDetail = { code: "UNKNOWN_ERROR", message: response.statusText };
      try {
        const body = (await response.json()) as { error?: ApiErrorDetail };
        if (body.error) detail = body.error;
      } catch {
        // Fall back to status text.
      }
      throw new ApiClientError(response.status, detail);
    }

    return (await response.json()) as NoteUploadResponse;
  }

  listNotes(params?: {
    limit?: number;
    offset?: number;
    status?: string;
  }): Promise<NoteListResponse> {
    const query = new URLSearchParams();
    if (params?.limit !== undefined) query.set("limit", String(params.limit));
    if (params?.offset !== undefined) query.set("offset", String(params.offset));
    if (params?.status) query.set("status", params.status);
    const qs = query.toString();
    const path = qs ? `${API_ENDPOINTS.notes.list}?${qs}` : API_ENDPOINTS.notes.list;
    return this.request<NoteListResponse>(path, { method: "GET" });
  }

  getNote(noteId: string): Promise<NoteResponse> {
    return this.request<NoteResponse>(API_ENDPOINTS.notes.get(noteId), { method: "GET" });
  }

  // ── Chat streaming ────────────────────────────────────────────────────────

  /**
   * Stream a chat message via SSE. Calls `callbacks.onChunk` for each text
   * delta, `onMessageId` when the assistant message ID annotation arrives,
   * `onError` on stream errors, and `onDone` when [DONE] is received.
   *
   * Compatible with the Vercel AI SDK wire format produced by the FastAPI
   * `/v1/chat/{thread_id}/message` endpoint.
   */
  async streamMessage(
    threadId: string,
    payload: SendMessageRequest,
    callbacks: StreamCallbacks,
    signal?: AbortSignal,
  ): Promise<void> {
    const headers = await this.authHeaders();
    headers.set("Content-Type", "application/json");

    const response = await fetch(`${this.baseUrl}${API_ENDPOINTS.chat.sendMessage(threadId)}`, {
      method: "POST",
      headers,
      body: JSON.stringify(payload),
      signal,
    });

    if (!response.ok || !response.body) {
      callbacks.onError?.(`Stream request failed: HTTP ${response.status}`);
      callbacks.onDone?.();
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop() ?? "";

      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const raw = line.slice(6).trim();
        if (raw === "[DONE]") {
          callbacks.onDone?.();
          return;
        }
        try {
          const chunk = JSON.parse(raw) as SseChunk;
          if (chunk.type === "text-delta") {
            callbacks.onChunk(chunk.textDelta);
          } else if (chunk.type === "message-annotations") {
            const id = chunk.annotations[0]?.messageId;
            if (id) callbacks.onMessageId?.(id);
          } else if (chunk.type === "error") {
            callbacks.onError?.(chunk.error);
          }
        } catch {
          // Malformed SSE line — skip.
        }
      }
    }
    callbacks.onDone?.();
  }
}
