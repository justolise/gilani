import { fetch as expoFetch } from "expo/fetch";
import { ENV } from "../config/env";
import { ApiClientError } from "../lib/errors";

export interface MeProfile {
  user_id: string;
  email: string | null;
  status: string;
  roles: string[];
  display_name?: string | null;
  curriculum?: string | null;
  grade_level?: string | null;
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
  thread_id: string;
  status: string;
  reason?: string | null;
  resolution_notes?: string | null;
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
      threadTitle?: string;
      sources?: CitationSource[];
      citationAudit?: CitationAudit;
    }
  | { type: "error"; errorText?: string }
  | { type: "done" };

let onUnauthorizedHandler: (() => void) | null = null;

export function setOnUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorizedHandler = fn;
}

async function requestJson<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers: Record<string, string> = {
    ...(init.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(`${ENV.apiBaseUrl}${path}`, {
    ...init,
    headers,
  });

  if (!res.ok) {
    if (res.status === 401 && token && onUnauthorizedHandler) {
      onUnauthorizedHandler();
    }
    const raw = await res.text().catch(() => "");
    let msg = raw || `Request failed (${res.status})`;
    let code: string | undefined;
    try {
      const parsed = JSON.parse(raw) as {
        detail?: string;
        message?: string;
        code?: string;
      };
      if (parsed.detail) msg = String(parsed.detail);
      else if (parsed.message) msg = String(parsed.message);
      if (parsed.code) code = String(parsed.code);
    } catch {
      // keep raw
    }
    const retryAfterHeader = res.headers.get("Retry-After");
    const retryAfter = retryAfterHeader ? Number(retryAfterHeader) : undefined;
    throw new ApiClientError(
      res.status,
      msg,
      code,
      Number.isFinite(retryAfter) ? retryAfter : undefined,
    );
  }

  if (res.status === 204) return undefined as T;
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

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
      token_type?: string;
      is_new_user: boolean;
    }>("/v1/auth/otp/verify", null, {
      method: "POST",
      body: JSON.stringify({ channel, destination, token }),
    });
  },

  getGoogleOAuthUrl(redirectTo: string) {
    return requestJson<{ url: string; provider: string }>(
      `/v1/auth/google?redirect_to=${encodeURIComponent(redirectTo)}`,
      null,
    );
  },

  completeProfile(
    token: string,
    payload: {
      display_name: string;
      role: "student" | "teacher";
      curriculum?: string;
      grade_level?: string;
      age_confirmed_18_plus?: boolean;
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
    payload: { reason?: string; teacher_email?: string },
  ) {
    return requestJson<EscalationItem>(`/v1/threads/${threadId}/escalate`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  async uploadChatAttachment(token: string, file: { uri: string; name: string; type: string }) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);

    return requestJson<{
      file_id: string;
      filename: string;
      content_type: string;
      url: string;
    }>("/v1/chat/attachments/upload", token, {
      method: "POST",
      body: form,
    });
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
        const res = await expoFetch(`${ENV.apiBaseUrl}/v1/chat/${threadId}/message`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify(payload),
          signal: controller.signal,
        });

        if (res.status === 401 && onUnauthorizedHandler) {
          onUnauthorizedHandler();
        }

        if (!res.ok || !res.body) {
          onEvent({
            type: "error",
            errorText:
              res.status === 429
                ? "Daily message limit reached. Upgrade or try again later."
                : "Could not get a response from GilaniAI.",
          });
          onEvent({ type: "done" });
          return;
        }

        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() ?? "";

          for (const rawLine of lines) {
            const line = rawLine.trim();
            if (!line.startsWith("data:")) continue;
            const rawPayload = line.slice(5).trim();
            if (!rawPayload) continue;
            if (rawPayload === "[DONE]") {
              onEvent({ type: "done" });
              return;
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
                    threadTitle:
                      typeof first.threadTitle === "string" ? first.threadTitle : undefined,
                    sources: Array.isArray(first.sources)
                      ? (first.sources as CitationSource[])
                      : undefined,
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
              // Ignore malformed/keepalive frames.
            }
          }
        }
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
  listNotes(token: string) {
    return requestJson<{ items: NoteItem[]; total?: number }>("/v1/notes", token);
  },

  uploadNote(token: string, file: { uri: string; name: string; type: string }, title?: string) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);
    if (title) form.append("title", title);
    return requestJson<NoteItem>("/v1/notes/upload", token, {
      method: "POST",
      body: form,
    });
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
    return requestJson<{ url: string; filename?: string }>(
      `/v1/resources/${resourceId}/download`,
      token,
    );
  },

  // ── Billing, Rate Limits & M-Pesa ──────────────────────────────────────────
  getWallet(token: string) {
    return requestJson<WalletBalanceResponse>("/v1/payments/wallet", token);
  },

  listPlans(token: string) {
    return requestJson<{ plans: PlanDetailsResponse[] }>("/v1/payments/plans", token);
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
    return requestJson<void>("/v1/notifications/mark-read", token, {
      method: "POST",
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

  updateSettings(token: string, payload: { pedagogy: Partial<PedagogicalSettings> }) {
    return requestJson<SettingsResponse>("/v1/settings", token, {
      method: "PUT",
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

  listTeacherEscalations(token: string, status?: string) {
    const qs = status && status !== "all" ? `?status=${status}&limit=30` : "?limit=30";
    return requestJson<{ items: EscalationItem[] }>(`/v1/teacher/escalations${qs}`, token);
  },

  reviewTeacherEscalation(token: string, escalationId: string, resolutionNotes: string) {
    return requestJson<EscalationItem>(`/v1/teacher/escalations/${escalationId}/review`, token, {
      method: "POST",
      body: JSON.stringify({
        status: "resolved",
        resolution_notes: resolutionNotes,
      }),
    });
  },

  submitContactMessage(payload: { name: string; email: string; subject: string; message: string }) {
    return requestJson<{ message?: string }>("/v1/contact", null, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },
};
