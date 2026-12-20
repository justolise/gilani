import { fetch as expoFetch } from "expo/fetch";
import { ENV } from "../config/env";
import { ApiClientError } from "../lib/errors";
import { clearStoredToken, getStoredRefreshToken, setStoredSession } from "../lib/session";

export interface MeProfile {
  user_id: string;
  email: string | null;
  status: string;
  roles: string[];
  display_name?: string | null;
  curriculum?: string | null;
  grade_level?: string | null;
  onboarding_completed: boolean;
}

export interface ThreadSummary {
  id: string;
  title?: string | null;
  subject?: string | null;
  curriculum?: string | null;
  updated_at?: string;
}

export interface CitationSource {
  id?: string;
  citation_id?: string;
  title?: string;
  url?: string;
  source_url?: string;
  source_type?: string;
  sourceType?: string;
  source_class?: string;
  sourceClass?: string;
  curriculum?: string;
  subject?: string;
  level?: string;
  resource_type?: string;
  resourceType?: string;
  academic_year?: string | number;
  academicYear?: string | number;
  page_numbers?: number[];
  pageNumbers?: number[];
  attribution?: string;
  source_attribution?: string;
  license?: string;
  license_name?: string;
}

export interface CitationAudit {
  available_ids: string[];
  cited_ids: string[];
  unknown_ids: string[];
  has_unknown_ids: boolean;
}

export interface TutorActivityStep {
  id: string;
  toolName: string;
  label: string;
  status: "active" | "completed" | "error";
  detail?: string;
}

export interface MessageAttachment {
  filename: string;
  url: string;
  contentType?: string;
}

export interface MessageListResponse {
  messages: Array<{
    id: string;
    conversation_id: string;
    role: string;
    content: string;
    parts?: unknown[];
    status?: string | null;
    created_at?: string | null;
  }>;
  total: number;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  attachment?: MessageAttachment;
  sources?: CitationSource[];
  citationAudit?: CitationAudit;
  thinking?: string;
  activitySteps?: TutorActivityStep[];
  feedback?: "up" | "down" | null;
  status?: string | null;
  errorText?: string;
}

export interface NoteItem {
  id: string;
  title: string;
  status: string;
  summary?: string | null;
  created_at: string;
}

export interface QuizQuestionItem {
  id: string;
  question: string;
  options: string[];
  difficulty?: string;
  topic?: string;
}

export interface QuizResponse {
  id: string;
  topic: string;
  difficulty: string;
  questions: QuizQuestionItem[];
  created_at?: string | null;
}

export interface QuizAnswerFeedback {
  question_id: string;
  selected_index: number;
  correct_index: number;
  correct: boolean;
  correct_answer: string;
  explanation: string;
}

export interface QuizProgressResponse {
  attempts_count: number;
  average_score: number | null;
  latest_score: number | null;
  questions_answered: number;
  correct_answers: number;
  topic_performance: Array<{
    topic: string;
    questions_answered: number;
    correct_answers: number;
    accuracy: number;
    needs_review: boolean;
  }>;
  recent_attempts: Array<{
    quiz_id: string;
    topic: string;
    score: number;
    total: number;
    created_at?: string | null;
  }>;
}

export interface StudyPlanItem {
  id: string;
  scheduled_date: string;
  subject: string;
  topic: string;
  duration_minutes: number;
  completed: boolean;
}

export interface StudyPlanResponse {
  id: string;
  goal: string;
  exam_date?: string | null;
  items: StudyPlanItem[];
  created_at?: string | null;
}

export interface RevisionScheduleItem {
  id: string;
  topic: string;
  interval_days: number;
  next_review_at: string;
  is_due: boolean;
}

export interface LearningResourceItem {
  id: string;
  title: string;
  subject?: string | null;
  curriculum?: string | null;
  level?: string | null;
  resource_type?: string | null;
  description?: string | null;
}

export interface WalletBalanceResponse {
  balance_tokens: number;
  active_plan: string;
  plan_expires_at?: string | null;
}

export interface PlanDetailsResponse {
  id: string;
  label: string;
  description: string;
  price_kes: number;
  daily_messages: number;
  daily_quizzes: number;
  daily_planners: number;
  daily_notes: number;
  features: string[];
}

export interface RateLimitBucket {
  used: number;
  limit: number;
  remaining: number;
}

export interface RateLimitStatusResponse {
  plan: string;
  messages?: RateLimitBucket;
  quizzes?: RateLimitBucket;
  planners?: RateLimitBucket;
  notes?: RateLimitBucket;
}

export interface MpesaInitiateResponse {
  payment_id: string;
  checkout_request_id: string | null;
  customer_message: string;
  amount_kes: number;
  plan: string;
}

export interface PaymentStatusResponse {
  id: string;
  status: string;
  amount_kes: number;
  plan_key?: string | null;
  provider_receipt?: string | null;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  type: string;
  read: boolean;
  created_at?: string | null;
}

export interface PedagogicalSettings {
  tutor_tone: string;
  tutor_style: string;
  tutor_depth: string;
  latex_auto_render?: boolean;
  code_execution_enabled?: boolean;
}

export interface SettingsResponse {
  user_id: string;
  pedagogy: PedagogicalSettings;
}

export interface EscalationItem {
  id: string;
  conversation_id: string;
  user_id?: string;
  student_display_name?: string | null;
  reviewer_id?: string | null;
  status: string;
  reason?: string | null;
  resolution_note?: string | null;
  created_at?: string | null;
  resolved_at?: string | null;
  user_display_name?: string | null;
}

export interface TeacherLookupResponse {
  id: string;
  email: string;
  display_name: string;
}

export interface AdminUserListResponse {
  users: AdminUserItem[];
  total: number;
}

export interface AdminResourceItem {
  id: string;
  title: string;
  description?: string | null;
  curriculum: string;
  subject: string;
  level?: string | null;
  resource_type: string;
  publication_status: "draft" | "published" | "archived" | string;
  access_type: "public" | "restricted" | string;
  redistribution_allowed: boolean;
  license_name?: string | null;
  source_attribution?: string | null;
  file_name: string;
  file_size_bytes: number;
  ingestion_status: string;
  created_at: string;
}

export interface AdminResourceListResponse {
  items: AdminResourceItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AdminUserItem {
  user_id: string;
  email?: string | null;
  display_name?: string | null;
  curriculum?: string | null;
  grade_level?: string | null;
  role: string;
  plan_key?: string;
  conversation_count?: number;
  created_at: string;
}

export interface AdminStatsResponse {
  total_users?: number;
  active_users?: number;
  total_conversations?: number;
  total_messages?: number;
  pending_escalations?: number;
  completed_payments?: number;
  revenue_kes?: number;
  [key: string]: unknown;
}

export interface AdminPaymentItem {
  id: string;
  user_id: string;
  user_email?: string | null;
  plan_key?: string | null;
  amount_kes: number;
  status: string;
  provider?: string | null;
  provider_receipt?: string | null;
  created_at?: string | null;
}

export interface AdminContactMessage {
  id: string;
  name: string;
  email: string;
  subject: string;
  message: string;
  created_at?: string | null;
}

export interface AdminFeedbackItem {
  id: string;
  user_id?: string;
  rating: number;
  comment?: string | null;
  created_at?: string | null;
}

export type StreamEvent =
  | { type: "text-delta"; textDelta: string }
  | { type: "step-start"; step?: string }
  | { type: "tool-call"; toolCallId: string; toolName: string }
  | { type: "tool-result"; toolCallId: string; toolName: string; ok?: boolean }
  | { type: "tool-status"; toolName?: string; status?: string; message?: string }
  | { type: "activity"; activityId?: string; label?: string; status?: string }
  | { type: "reasoning"; text?: string }
  | {
      type: "annotations";
      messageId?: string;
      userMessageId?: string;
      threadTitle?: string;
      sources?: CitationSource[];
      citationAudit?: CitationAudit;
    }
  | { type: "error"; errorText?: string }
  | { type: "done" };

function dispatchSseLine(rawLine: string, onEvent: (event: StreamEvent) => void): boolean {
  const line = rawLine.trim();
  if (!line.startsWith("data:")) return false;
  const rawPayload = line.slice(5).trim();
  if (!rawPayload) return false;
  if (rawPayload === "[DONE]") {
    onEvent({ type: "done" });
    return true;
  }

  try {
    const parsed = JSON.parse(rawPayload) as Record<string, unknown>;
    const type = String(parsed.type ?? "");

    if (type === "text-delta" && typeof parsed.textDelta === "string") {
      onEvent({ type: "text-delta", textDelta: parsed.textDelta });
    } else if (type === "step-start") {
      onEvent({
        type: "step-start",
        step: typeof parsed.step === "string" ? parsed.step : undefined,
      });
    } else if (type === "tool-call") {
      onEvent({
        type: "tool-call",
        toolCallId: String(parsed.toolCallId ?? Date.now()),
        toolName: String(parsed.toolName ?? "tool"),
      });
    } else if (type === "tool-result") {
      onEvent({
        type: "tool-result",
        toolCallId: String(parsed.toolCallId ?? ""),
        toolName: String(parsed.toolName ?? "tool"),
        ok: typeof parsed.ok === "boolean" ? parsed.ok : true,
      });
    } else if (type === "tool-status") {
      onEvent({
        type: "tool-status",
        toolName: typeof parsed.toolName === "string" ? parsed.toolName : undefined,
        status: typeof parsed.status === "string" ? parsed.status : undefined,
        message: typeof parsed.message === "string" ? parsed.message : undefined,
      });
    } else if (type === "activity") {
      onEvent({
        type: "activity",
        activityId: typeof parsed.activityId === "string" ? parsed.activityId : undefined,
        label: typeof parsed.label === "string" ? parsed.label : undefined,
        status: typeof parsed.status === "string" ? parsed.status : undefined,
      });
    } else if (type === "reasoning" && typeof parsed.text === "string") {
      onEvent({ type: "reasoning", text: parsed.text });
    } else if (type === "message-annotations" && Array.isArray(parsed.annotations)) {
      const first = parsed.annotations[0] as Record<string, unknown> | undefined;
      if (first) {
        onEvent({
          type: "annotations",
          messageId: typeof first.messageId === "string" ? first.messageId : undefined,
          userMessageId: typeof first.userMessageId === "string" ? first.userMessageId : undefined,
          threadTitle: typeof first.threadTitle === "string" ? first.threadTitle : undefined,
          sources: Array.isArray(first.sources) ? (first.sources as CitationSource[]) : undefined,
          citationAudit:
            first.citationAudit && typeof first.citationAudit === "object"
              ? (first.citationAudit as CitationAudit)
              : undefined,
        });
      }
    } else if (type === "error") {
      onEvent({
        type: "error",
        errorText:
          typeof parsed.error === "string"
            ? parsed.error
            : typeof parsed.errorText === "string"
              ? parsed.errorText
              : "Tutor stream failed.",
      });
    }
  } catch {
    // Ignore malformed frames and SSE comments.
  }
  return false;
}

let onUnauthorizedHandler: (() => void) | null = null;
let onTokenRefreshedHandler: ((accessToken: string) => void) | null = null;

export function setOnUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorizedHandler = fn;
}

export function setOnTokenRefreshedHandler(fn: ((accessToken: string) => void) | null) {
  onTokenRefreshedHandler = fn;
}

const GET_CACHE = new Map<string, { expiresAt: number; data: unknown }>();
const IN_FLIGHT_GETS = new Map<string, Promise<unknown>>();
const CACHE_TTL_MS = 15_000;
const MAX_CACHE_ENTRIES = 100;
const REQUEST_TIMEOUT_MS = 20_000;

function wait(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

async function readStreamChunk(
  reader: ReadableStreamDefaultReader<Uint8Array>,
  timeoutMs = 45_000,
): Promise<ReadableStreamReadResult<Uint8Array>> {
  let timeout: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      reader.read(),
      new Promise<never>((_, reject) => {
        timeout = setTimeout(
          () => reject(new ApiClientError(408, "The tutor response stalled. Please try again.")),
          timeoutMs,
        );
      }),
    ]);
  } finally {
    if (timeout) clearTimeout(timeout);
  }
}

export function clearApiCache(prefix?: string) {
  if (!prefix) {
    GET_CACHE.clear();
    IN_FLIGHT_GETS.clear();
    return;
  }
  for (const key of GET_CACHE.keys()) {
    if (key.includes(prefix)) GET_CACHE.delete(key);
  }
  for (const key of IN_FLIGHT_GETS.keys()) {
    if (key.includes(prefix)) IN_FLIGHT_GETS.delete(key);
  }
}

function parseApiError(
  status: number,
  raw: string,
  retryAfterHeader?: string | null,
): ApiClientError {
  let msg = raw || `Request failed (${status})`;
  let code: string | undefined;
  try {
    const parsed = JSON.parse(raw) as {
      detail?: string;
      message?: string;
      code?: string;
      error?: { message?: string; code?: string };
    };
    if (parsed.error?.message) msg = String(parsed.error.message);
    else if (parsed.detail) msg = String(parsed.detail);
    else if (parsed.message) msg = String(parsed.message);
    if (parsed.error?.code) code = String(parsed.error.code);
    else if (parsed.code) code = String(parsed.code);
  } catch {
    // keep raw
  }
  const retryAfter = retryAfterHeader ? Number(retryAfterHeader) : undefined;
  return new ApiClientError(
    status,
    msg,
    code,
    Number.isFinite(retryAfter) ? retryAfter : undefined,
  );
}

let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(): Promise<string | null> {
  if (!refreshInFlight) {
    refreshInFlight = (async () => {
      const refreshToken = await getStoredRefreshToken();
      if (!refreshToken) {
        await clearStoredToken();
        onUnauthorizedHandler?.();
        return null;
      }

      let response: Response;
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
      try {
        response = await fetch(`${ENV.apiBaseUrl}/v1/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: refreshToken }),
          signal: controller.signal,
        });
      } catch {
        if (controller.signal.aborted) {
          throw new ApiClientError(408, "Session refresh timed out. Please try again.");
        }
        throw new ApiClientError(
          0,
          "Unable to refresh the session because the network is unavailable.",
        );
      } finally {
        clearTimeout(timeout);
      }

      if (!response.ok) {
        const raw = await response.text().catch(() => "");
        if (response.status === 400 || response.status === 401) {
          await clearStoredToken();
          onUnauthorizedHandler?.();
          return null;
        }
        throw parseApiError(response.status, raw, response.headers.get("Retry-After"));
      }

      const session = (await response.json()) as {
        access_token?: string;
        refresh_token?: string;
      };
      if (!session.access_token || !session.refresh_token) {
        throw new ApiClientError(
          502,
          "The authentication service returned an incomplete refreshed session.",
        );
      }
      await setStoredSession(session.access_token, session.refresh_token);
      clearApiCache();
      onTokenRefreshedHandler?.(session.access_token);
      return session.access_token;
    })().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

async function requestJson<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  const cacheKey = `${token || "anon"}:${path}`;
  const cacheableGet =
    method === "GET" &&
    !path.startsWith("/v1/auth/") &&
    !path.startsWith("/v1/payments/") &&
    path !== "/v1/payments";

  if (cacheableGet) {
    const cached = GET_CACHE.get(cacheKey);
    if (cached && cached.expiresAt > Date.now()) return cached.data as T;
    const inFlight = IN_FLIGHT_GETS.get(cacheKey);
    if (inFlight) return inFlight as Promise<T>;
  } else if (method !== "GET") {
    clearApiCache();
  }

  const perform = async (
    authToken: string | null,
    allowRefresh: boolean,
    networkRetry = 0,
  ): Promise<T> => {
    const headers: Record<string, string> = {
      ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init.headers as Record<string, string> | undefined),
    };
    if (authToken) headers.Authorization = `Bearer ${authToken}`;

    let res: Response;
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
    const abortFromCaller = () => controller.abort();
    init.signal?.addEventListener("abort", abortFromCaller, { once: true });
    try {
      res = await fetch(`${ENV.apiBaseUrl}${path}`, {
        ...init,
        headers,
        signal: controller.signal,
      });
    } catch {
      if (method === "GET" && networkRetry === 0 && !init.signal?.aborted) {
        await wait(350);
        return perform(authToken, allowRefresh, 1);
      }
      if (controller.signal.aborted && !init.signal?.aborted) {
        throw new ApiClientError(408, "Request timed out. Please try again.");
      }
      throw new ApiClientError(0, "Network error. Please check your connection and try again.");
    } finally {
      clearTimeout(timeout);
      init.signal?.removeEventListener("abort", abortFromCaller);
    }

    if (!res.ok) {
      const raw = await res.text().catch(() => "");
      if (method === "GET" && networkRetry === 0 && [502, 503, 504].includes(res.status)) {
        await wait(350);
        return perform(authToken, allowRefresh, 1);
      }
      const error = parseApiError(res.status, raw, res.headers.get("Retry-After"));

      if (res.status === 401 && authToken && allowRefresh) {
        clearApiCache();
        const refreshedToken = await refreshAccessToken();
        if (refreshedToken) return perform(refreshedToken, false);
        throw error;
      }

      if (res.status === 401 && authToken) {
        clearApiCache();
        await clearStoredToken();
        onUnauthorizedHandler?.();
      }
      throw error;
    }

    if (res.status === 204) return undefined as T;
    const responseText = await res.text();
    const parsed = (responseText ? JSON.parse(responseText) : undefined) as T;
    if (cacheableGet) {
      if (GET_CACHE.size >= MAX_CACHE_ENTRIES) {
        const oldestKey = GET_CACHE.keys().next().value;
        if (oldestKey) GET_CACHE.delete(oldestKey);
      }
      GET_CACHE.set(cacheKey, { expiresAt: Date.now() + CACHE_TTL_MS, data: parsed });
    }
    return parsed;
  };

  const exec = perform(token, true);
  if (cacheableGet) {
    IN_FLIGHT_GETS.set(cacheKey, exec);
    exec
      .finally(() => {
        if (IN_FLIGHT_GETS.get(cacheKey) === exec) IN_FLIGHT_GETS.delete(cacheKey);
      })
      .catch(() => {});
  }
  return exec;
}

function uploadMultipart<T>(path: string, token: string, form: FormData): Promise<T> {
  clearApiCache();
  return new Promise<T>((resolve, reject) => {
    const send = (authToken: string, hasRetried: boolean) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${ENV.apiBaseUrl}${path}`);
      xhr.timeout = 30_000;
      xhr.setRequestHeader("Authorization", `Bearer ${authToken}`);
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve((xhr.responseText ? JSON.parse(xhr.responseText) : undefined) as T);
          } catch {
            reject(new ApiClientError(xhr.status, "Invalid server response"));
          }
          return;
        }
        if (xhr.status === 401 && !hasRetried) {
          refreshAccessToken()
            .then((refreshedToken) => {
              if (refreshedToken) send(refreshedToken, true);
              else {
                reject(new ApiClientError(401, "Your session has expired. Please sign in again."));
              }
            })
            .catch(reject);
          return;
        }
        if (xhr.status === 401) {
          clearApiCache();
          void clearStoredToken();
          onUnauthorizedHandler?.();
        }
        reject(
          parseApiError(xhr.status, xhr.responseText || "", xhr.getResponseHeader("Retry-After")),
        );
      };
      xhr.onerror = () => reject(new ApiClientError(0, "Network error while uploading file."));
      xhr.ontimeout = () => reject(new ApiClientError(0, "Upload timed out. Please try again."));
      xhr.send(form);
    };
    send(token, false);
  });
}

const oauthCodeExchanges = new Map<
  string,
  Promise<{ access_token: string; refresh_token: string; is_new_user: boolean }>
>();

export const mobileApi = {
  // ── Auth & Identity ────────────────────────────────────────────────────────
  sendOtp(destination: string, channel: "email" | "sms" = "email") {
    return requestJson<{ message?: string }>("/v1/auth/otp/send", null, {
      method: "POST",
      body: JSON.stringify({ channel, destination }),
    });
  },

  verifyOtp(destination: string, token: string, channel: "email" | "sms" = "email") {
    return requestJson<{
      access_token: string;
      refresh_token: string;
      token_type?: string;
      is_new_user: boolean;
    }>("/v1/auth/otp/verify", null, {
      method: "POST",
      body: JSON.stringify({ channel, destination, token }),
    });
  },

  getGoogleOAuthUrl(redirectTo: string) {
    return requestJson<{ url: string; provider: string; code_verifier: string }>(
      `/v1/auth/google?redirect_to=${encodeURIComponent(redirectTo)}`,
      null,
    );
  },

  exchangeGoogleOAuthCode(code: string, codeVerifier: string) {
    const existing = oauthCodeExchanges.get(code);
    if (existing) return existing;
    const exchange = requestJson<{
      access_token: string;
      refresh_token: string;
      is_new_user: boolean;
    }>("/v1/auth/google/exchange", null, {
      method: "POST",
      body: JSON.stringify({ code, code_verifier: codeVerifier }),
    });
    oauthCodeExchanges.set(code, exchange);
    return exchange;
  },

  completeProfile(
    token: string,
    payload: {
      display_name: string;
      curriculum?: string;
      grade_level?: string;
      age_confirmed_18_plus: boolean;
    },
  ) {
    return requestJson<MeProfile>("/v1/auth/complete-profile", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  logout(token: string) {
    return requestJson<void>("/v1/auth/logout", token, { method: "POST" });
  },

  getMe(token: string) {
    return requestJson<MeProfile>("/v1/me", token);
  },

  updateMe(
    token: string,
    payload: { display_name?: string; curriculum?: string; grade_level?: string },
  ) {
    return requestJson<MeProfile>("/v1/me", token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  // ── Threads & Tutor Chat ───────────────────────────────────────────────────
  async listThreads(token: string, limit = 30, offset = 0) {
    const raw = await requestJson<{
      threads?: ThreadSummary[];
      items?: ThreadSummary[];
      total?: number;
    }>(`/v1/threads?limit=${limit}&offset=${offset}`, token);
    const list = raw?.threads ?? raw?.items ?? [];
    return { threads: list, total: raw?.total ?? list.length };
  },

  createThread(
    token: string,
    payload: { title?: string; subject?: string; curriculum?: string } = {},
  ) {
    return requestJson<ThreadSummary>("/v1/threads", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateThread(
    token: string,
    threadId: string,
    payload: { title?: string; subject?: string; curriculum?: string },
  ) {
    return requestJson<ThreadSummary>(`/v1/threads/${threadId}`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  generateThreadTitle(token: string, threadId: string) {
    return requestJson<ThreadSummary>(`/v1/threads/${threadId}/title`, token, {
      method: "POST",
    });
  },

  deleteThread(token: string, threadId: string) {
    return requestJson<void>(`/v1/threads/${threadId}`, token, {
      method: "DELETE",
    });
  },

  async listMessages(token: string, threadId: string, limit = 50, offset = 0) {
    const raw = await requestJson<{
      messages?: Array<Record<string, unknown>>;
      items?: Array<Record<string, unknown>>;
      total?: number;
    }>(`/v1/threads/${threadId}/messages?limit=${limit}&offset=${offset}`, token);
    const list = raw?.messages ?? raw?.items ?? [];
    return { messages: list, total: raw?.total ?? list.length };
  },

  editMessage(token: string, threadId: string, messageId: string, content: string) {
    return requestJson<{ edited_message: Record<string, unknown> }>(
      `/v1/threads/${threadId}/messages/${messageId}`,
      token,
      {
        method: "PATCH",
        body: JSON.stringify({ content }),
      },
    );
  },

  deleteMessage(token: string, threadId: string, messageId: string) {
    return requestJson<void>(`/v1/threads/${threadId}/messages/${messageId}`, token, {
      method: "DELETE",
    });
  },

  sendFeedback(token: string, threadId: string, messageId: string, rating: "up" | "down") {
    return requestJson<void>(`/v1/threads/${threadId}/messages/${messageId}/feedback`, token, {
      method: "POST",
      body: JSON.stringify({ rating: rating === "up" ? 5 : 1 }),
    });
  },

  escalateThread(
    token: string,
    threadId: string,
    payload: { reason?: string; reviewer_id?: string | null },
  ) {
    return requestJson<EscalationItem>(`/v1/threads/${threadId}/escalate`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  lookupTeacher(token: string, email: string) {
    return requestJson<TeacherLookupResponse>(
      `/v1/teacher/lookup?email=${encodeURIComponent(email.trim())}`,
      token,
    );
  },

  async uploadChatAttachment(token: string, file: { uri: string; name: string; type: string }) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);

    return uploadMultipart<{
      file_id: string;
      filename: string;
      content_type: string;
      url: string;
    }>("/v1/chat/attachments/upload", token, form);
  },

  streamChatMessage(
    token: string,
    threadId: string,
    payload: {
      messages: Array<{ role: "user" | "assistant" | "system"; content: string }>;
      is_retry?: boolean;
      attachment_url?: string | null;
    },
    onEvent: (event: StreamEvent) => void,
  ): () => void {
    const controller = new AbortController();

    (async () => {
      try {
        const requestStream = (authToken: string) =>
          expoFetch(`${ENV.apiBaseUrl}/v1/chat/${threadId}/message`, {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              Accept: "text/event-stream",
              Authorization: `Bearer ${authToken}`,
            },
            body: JSON.stringify(payload),
            signal: controller.signal,
          });

        let res = await requestStream(token);
        if (res.status === 401) {
          const refreshedToken = await refreshAccessToken();
          if (refreshedToken) {
            res = await requestStream(refreshedToken);
          } else {
            onEvent({
              type: "error",
              errorText: "Your session has expired. Please sign in again.",
            });
            onEvent({ type: "done" });
            return;
          }
        }

        if (!res.ok) {
          const rawError = await res.text().catch(() => "");
          const apiError = parseApiError(res.status, rawError, res.headers.get("Retry-After"));
          onEvent({
            type: "error",
            errorText:
              res.status === 429
                ? "Daily message limit reached. Upgrade or try again later."
                : apiError.message,
          });
          onEvent({ type: "done" });
          return;
        }
        if (!res.body) {
          onEvent({ type: "error", errorText: "The tutor returned an empty response." });
          onEvent({ type: "done" });
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await readStreamChunk(reader).catch(async (error) => {
            await reader.cancel().catch(() => {});
            throw error;
          });
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          for (const rawLine of lines) {
            if (dispatchSseLine(rawLine, onEvent)) return;
          }
        }
        buffer += decoder.decode();
        if (buffer.trim() && dispatchSseLine(buffer, onEvent)) return;
        onEvent({ type: "done" });
      } catch (err) {
        if (!controller.signal.aborted) {
          onEvent({
            type: "error",
            errorText:
              err instanceof Error && err.message
                ? err.message
                : "Unable to reach GilaniAI right now.",
          });
        }
        onEvent({ type: "done" });
      }
    })();

    return () => {
      controller.abort();
    };
  },

  // ── Notes ──────────────────────────────────────────────────────────────────
  listNotes(token: string, search?: string, limit = 50, offset = 0, status?: string) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) qs.set("search", search.trim());
    if (status) qs.set("status", status);
    return requestJson<{ items: NoteItem[]; total: number; limit: number; offset: number }>(
      `/v1/notes?${qs.toString()}`,
      token,
    );
  },

  getNote(token: string, noteId: string) {
    return requestJson<NoteItem>(`/v1/notes/${noteId}`, token);
  },

  uploadNote(token: string, file: { uri: string; name: string; type: string }, title?: string) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);
    if (title) form.append("title", title);
    return uploadMultipart<NoteItem>("/v1/notes/upload", token, form);
  },

  retryNote(token: string, noteId: string) {
    return requestJson<NoteItem>(`/v1/notes/${noteId}/retry`, token, {
      method: "POST",
    });
  },

  deleteNote(token: string, noteId: string) {
    return requestJson<void>(`/v1/notes/${noteId}`, token, {
      method: "DELETE",
    });
  },

  // ── Quizzes ────────────────────────────────────────────────────────────────
  getQuizOptions(token: string) {
    return requestJson<{
      plan: string;
      max_questions: number;
      difficulties: string[];
      quizzes_used_today: number;
      quizzes_max_today: number;
    }>("/v1/quizzes/options", token);
  },

  listQuizzes(token: string) {
    return requestJson<{ quizzes: QuizResponse[]; total: number }>("/v1/quizzes", token);
  },

  getQuizProgress(token: string) {
    return requestJson<QuizProgressResponse>("/v1/quizzes/progress", token);
  },

  generateQuiz(
    token: string,
    payload: { topic: string; difficulty?: string; question_count?: number },
  ) {
    return requestJson<QuizResponse>("/v1/quizzes", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  checkQuizAnswer(
    token: string,
    quizId: string,
    payload: { question_id: string; selected_index: number },
  ) {
    return requestJson<QuizAnswerFeedback>(`/v1/quizzes/${quizId}/answers/check`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  submitQuizAttempt(token: string, quizId: string, answers: Record<string, number>) {
    return requestJson<{ score: number; total: number }>(`/v1/quizzes/${quizId}/attempts`, token, {
      method: "POST",
      body: JSON.stringify({ answers }),
    });
  },

  deleteQuiz(token: string, quizId: string) {
    return requestJson<void>(`/v1/quizzes/${quizId}`, token, {
      method: "DELETE",
    });
  },

  // ── Planner & Spaced Repetition ────────────────────────────────────────────
  listStudyPlans(token: string) {
    return requestJson<{ plans: StudyPlanResponse[]; total: number }>("/v1/study-plans", token);
  },

  generateStudyPlan(
    token: string,
    payload: {
      goal: string;
      exam_date?: string | null;
      subjects?: string[];
      daily_hours?: number;
    },
  ) {
    return requestJson<StudyPlanResponse>("/v1/study-plans", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  toggleStudyPlanItem(token: string, itemId: string, completed: boolean) {
    return requestJson<StudyPlanItem>(`/v1/study-plans/items/${itemId}`, token, {
      method: "PATCH",
      body: JSON.stringify({ completed }),
    });
  },

  deleteStudyPlan(token: string, planId: string) {
    return requestJson<void>(`/v1/study-plans/${planId}`, token, {
      method: "DELETE",
    });
  },

  getRevisionSchedule(token: string) {
    return requestJson<{ due_count: number; items: RevisionScheduleItem[] }>("/v1/revision", token);
  },

  // ── Resources Library ──────────────────────────────────────────────────────
  listResources(token: string, search?: string, curriculum?: string) {
    const qs = new URLSearchParams();
    if (search?.trim()) qs.set("search", search.trim());
    if (curriculum?.trim() && curriculum !== "All") {
      qs.set("curriculum", curriculum.trim());
    }
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return requestJson<{ items: LearningResourceItem[]; total?: number }>(
      `/v1/resources${suffix}`,
      token,
    );
  },

  getResourceDownloadUrl(token: string, resourceId: string) {
    return requestJson<{ download_url: string; expires_in_seconds?: number }>(
      `/v1/resources/${resourceId}/download`,
      token,
    );
  },

  // ── Billing, Rate Limits & M-Pesa ──────────────────────────────────────────
  getWallet(token: string) {
    return requestJson<WalletBalanceResponse>("/v1/payments/wallet", token);
  },

  listPlans(token: string) {
    return requestJson<PlanDetailsResponse[]>("/v1/payments/plans", token);
  },

  getRateLimits(token: string) {
    return requestJson<RateLimitStatusResponse>("/v1/rate-limits/status", token);
  },

  initiateMpesaPayment(
    token: string,
    payload: {
      phone: string;
      plan: "pro" | "topup";
      amount?: number;
      idempotency_key: string;
    },
  ) {
    return requestJson<MpesaInitiateResponse>("/v1/payments/mpesa/initiate", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  getPaymentStatus(token: string, paymentId: string) {
    return requestJson<PaymentStatusResponse>(`/v1/payments/${paymentId}`, token);
  },

  // ── Notifications, Settings, Teacher & Support ─────────────────────────────
  listNotifications(token: string) {
    return requestJson<{ items: NotificationItem[]; unread_count: number }>(
      "/v1/notifications",
      token,
    );
  },

  markNotificationsRead(token: string, ids?: string[]) {
    return requestJson<{ marked_count?: number }>("/v1/notifications/mark-read", token, {
      method: "PATCH",
      body: JSON.stringify(ids ? { notification_ids: ids } : {}),
    });
  },

  deleteNotification(token: string, id: string) {
    return requestJson<void>(`/v1/notifications/${id}`, token, {
      method: "DELETE",
    });
  },

  clearNotifications(token: string) {
    return requestJson<void>("/v1/notifications", token, {
      method: "DELETE",
    });
  },

  getSettings(token: string) {
    return requestJson<SettingsResponse>("/v1/settings", token);
  },

  updateSettings(
    token: string,
    payload: { pedagogy?: Partial<PedagogicalSettings>; notifications?: Record<string, boolean> },
  ) {
    return requestJson<SettingsResponse>("/v1/settings", token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  clearChatHistory(token: string) {
    return requestJson<void>("/v1/settings/clear-chat", token, {
      method: "POST",
    });
  },

  exportUserData(token: string) {
    return requestJson<Record<string, unknown>>("/v1/settings/export", token);
  },

  requestAccountDeletion(token: string) {
    return requestJson<{ message?: string }>("/v1/settings/request-deletion", token, {
      method: "POST",
    });
  },

  confirmAccountDeletion(token: string, otp: string) {
    return requestJson<{ deleted?: boolean; message?: string }>(
      "/v1/settings/confirm-deletion",
      token,
      {
        method: "POST",
        body: JSON.stringify({ otp }),
      },
    );
  },

  listTeacherEscalations(token: string, status?: string) {
    const qs = status && status !== "all" ? `?status=${status}&limit=50` : "?limit=50";
    return requestJson<EscalationItem[]>(`/v1/teacher/escalations${qs}`, token);
  },

  listTeacherEscalationMessages(token: string, escalationId: string, limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return requestJson<MessageListResponse>(
      `/v1/teacher/escalations/${escalationId}/messages?${qs.toString()}`,
      token,
    );
  },

  reviewTeacherEscalation(
    token: string,
    escalationId: string,
    payload: { status: "in_review" | "resolved" | "closed"; resolution_note?: string | null },
  ) {
    return requestJson<EscalationItem>(`/v1/teacher/escalations/${escalationId}/review`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  // ── Admin Workspace ────────────────────────────────────────────────────────
  getAdminStats(token: string) {
    return requestJson<AdminStatsResponse>("/v1/admin/stats", token);
  },

  listAdminUsers(token: string, search?: string, limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) qs.set("search", search.trim());
    return requestJson<AdminUserListResponse>(`/v1/admin/users?${qs.toString()}`, token);
  },

  updateAdminUserRole(token: string, userId: string, role: "student" | "teacher" | "admin") {
    return requestJson<AdminUserItem>(`/v1/admin/users/${userId}/role`, token, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  },

  updateAdminUserPlan(token: string, userId: string, planKey: "free" | "pro", durationDays = 30) {
    return requestJson<Record<string, unknown>>(`/v1/admin/users/${userId}/plan`, token, {
      method: "PATCH",
      body: JSON.stringify({ plan_key: planKey, duration_days: durationDays }),
    });
  },

  resetAdminRateLimits(token: string, userId: string) {
    return requestJson<Record<string, unknown>>(`/v1/admin/rate-limits/${userId}/reset`, token, {
      method: "POST",
    });
  },

  listAdminEscalations(token: string) {
    return requestJson<EscalationItem[] | { items: EscalationItem[] }>(
      "/v1/admin/escalations?limit=50",
      token,
    );
  },

  listAdminPayments(token: string) {
    return requestJson<AdminPaymentItem[] | { items: AdminPaymentItem[] }>(
      "/v1/admin/payments?limit=50",
      token,
    );
  },

  checkAdminStuckPayments(token: string) {
    return requestJson<Record<string, unknown>>("/v1/admin/payments/stuck-check", token);
  },

  listAdminContactMessages(token: string) {
    return requestJson<AdminContactMessage[] | { items: AdminContactMessage[] }>(
      "/v1/admin/contact-messages?limit=50",
      token,
    );
  },

  listAdminNewsletterSubscribers(token: string) {
    return requestJson<
      | Array<{ id: string; email: string; created_at?: string }>
      | { items: Array<{ id: string; email: string; created_at?: string }> }
    >("/v1/admin/newsletter-subscribers?limit=50", token);
  },

  listAdminFeedback(token: string) {
    return requestJson<AdminFeedbackItem[] | { items: AdminFeedbackItem[] }>(
      "/v1/admin/feedback?limit=50",
      token,
    );
  },

  broadcastAdminNotification(
    token: string,
    payload: { title: string; message: string; type?: string },
  ) {
    return requestJson<Record<string, unknown>>("/v1/admin/notifications/broadcast", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  listAdminResources(token: string, limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return requestJson<AdminResourceListResponse>(`/v1/admin/resources?${qs.toString()}`, token);
  },

  updateAdminResource(
    token: string,
    resourceId: string,
    payload: { publication_status?: "draft" | "published" | "archived" },
  ) {
    return requestJson<AdminResourceItem>(`/v1/admin/resources/${resourceId}`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  retryAdminResourceIngestion(token: string, resourceId: string) {
    return requestJson<AdminResourceItem>(
      `/v1/admin/resources/${resourceId}/retry-ingestion`,
      token,
      { method: "POST" },
    );
  },

  archiveAdminResource(token: string, resourceId: string) {
    return requestJson<void>(`/v1/admin/resources/${resourceId}`, token, {
      method: "DELETE",
    });
  },

  uploadAdminResource(
    token: string,
    file: { uri: string; name: string; type: string },
    fields: {
      title: string;
      curriculum: string;
      subject: string;
      level?: string;
      resource_type?: string;
    },
  ) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);
    form.append("title", fields.title);
    form.append("curriculum", fields.curriculum);
    form.append("subject", fields.subject);
    form.append("level", fields.level || "Grade 1");
    form.append("resource_type", fields.resource_type || "notes");
    return uploadMultipart<Record<string, unknown>>("/v1/admin/resources", token, form);
  },

  submitContactMessage(payload: { name: string; email: string; subject: string; message: string }) {
    return requestJson<{ message?: string }>("/v1/contact", null, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
