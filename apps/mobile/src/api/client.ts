import { fetch as expoFetch } from "expo/fetch";
import { ENV } from "../config/env";
import { ApiClientError } from "../lib/errors";
import { getIncompleteStreamError, parseApiErrorBody, parseSseLine } from "./stream-utils.mjs";
import { normalizeRateLimitStatus } from "./rate-limit-utils.mjs";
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
  status: "waiting" | "active" | "completed" | "error";
  detail?: string;
}

export interface MessageAttachment {
  fileId?: string;
  filename: string;
  url: string;
  contentType?: string;
  previewUrl?: string;
  sizeBytes?: number;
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

export interface BillingEstimate {
  estimatedCredits: number;
  includedCredits: number;
  purchasedCredits: number;
  maxOperationCredits: number | null;
}

export interface ChatMessageItem {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  attachment?: MessageAttachment;
  attachments?: MessageAttachment[];
  sources?: CitationSource[];
  citationAudit?: CitationAudit;
  activitySteps?: TutorActivityStep[];
  billingEstimate?: BillingEstimate;
  feedback?: "up" | "down" | null;
  status?: string | null;
  errorText?: string;
}

export interface NoteItem {
  id: string;
  title: string;
  status: string;
  summary?: string | null;
  content?: string | null;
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
  topic?: string;
}

export interface QuizAttemptResponse {
  id: string;
  quiz_id: string;
  user_id: string;
  score: number;
  total: number;
  answers: Record<string, unknown>;
  attempt_number: number;
  max_attempts: number;
  created_at?: string | null;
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
  repetitions: number;
  last_accuracy: number;
  last_reviewed_at: string;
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

export interface AIMonthlySpendStatus {
  plan_key: string;
  period_start: string;
  period_end: string;
  monthly_included_credits: number;
  monthly_credit_spend_cap: number | null;
  spent_credits: number;
  remaining_credits: number | null;
}

export interface AIUsageHistoryItem {
  operation_id: string;
  created_at: string;
  task_type: string;
  provider_key: string;
  model_key: string;
  status: "completed" | "interrupted" | "failed" | "partial" | string;
  usage_source: "provider" | "provider_total_only" | "estimated" | "unknown" | string;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  quoted_customer_charge_credits: number | null;
  quoted_customer_charge_exact: string | number | null;
}

export interface PaymentHistoryItem {
  id: string;
  status: string;
  amount_kes: number;
  currency: string;
  plan_key?: string | null;
  topup_credits: number;
  checkout_request_id?: string | null;
  provider_receipt?: string | null;
  created_at: string;
  updated_at: string;
}

export interface StudentEscalationItem {
  id: string;
  conversation_id: string;
  reason?: string | null;
  status: string;
  reviewer_id?: string | null;
  reviewer_display_name?: string | null;
  resolved_at?: string | null;
  created_at?: string | null;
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
  available: boolean;
  plan: string;
  messages: RateLimitBucket;
  quizzes: RateLimitBucket;
  planners: RateLimitBucket;
  notes: RateLimitBucket;
  resets_in_seconds: number;
}

interface RateLimitApiResponse {
  available: boolean;
  plan: string;
  daily_messages_limit: number;
  daily_messages_remaining: number;
  daily_quizzes_limit: number;
  daily_quizzes_remaining: number;
  daily_planners_limit: number;
  daily_planners_remaining: number;
  daily_notes_limit: number;
  daily_notes_remaining: number;
  resets_in_seconds: number;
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

export interface ConsentSettings {
  disclaimer_accepted?: boolean;
  cookie_consent?: boolean;
  cookie_categories?: string[];
  analytics_consent?: boolean;
}

export interface SettingsResponse {
  user_id: string;
  email?: string | null;
  roles?: string[];
  display_name?: string | null;
  curriculum?: string | null;
  grade_level?: string | null;
  pedagogy: PedagogicalSettings;
  consent?: ConsentSettings;
  custom_preferences?: Record<string, unknown>;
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

export type TeacherApplicationType = "independent" | "school";
export type TeacherApplicationStatus =
  "pending" | "needs_information" | "approved" | "rejected" | "withdrawn";

export interface TeacherApplicationPayload {
  application_type: TeacherApplicationType;
  school_id?: string;
  school_name?: string;
  school_contact_email?: string;
  school_website?: string;
  subjects: string[];
  qualifications: string[];
  years_experience: number;
  professional_bio: string;
}

export interface TeacherApplicationUpdatePayload {
  subjects: string[];
  qualifications: string[];
  years_experience: number;
  professional_bio: string;
}

export interface TeacherSchoolOption {
  id: string;
  name: string;
  slug: string;
  website?: string | null;
}

export interface TeacherSchoolListResponse {
  items: TeacherSchoolOption[];
  total: number;
}

export interface TeacherApplication {
  id: string;
  application_type: TeacherApplicationType;
  school_id?: string | null;
  school_name?: string | null;
  school_status?: string | null;
  subjects: string[];
  qualifications: string[];
  years_experience: number;
  professional_bio: string;
  status: TeacherApplicationStatus;
  submitted_at: string;
  reviewed_at?: string | null;
  review_note?: string | null;
}

export interface TeacherProfileSummary {
  application_type: TeacherApplicationType;
  school_id?: string | null;
  subjects: string[];
  qualifications: string[];
  years_experience: number;
  professional_bio: string;
  verification_status: "pending" | "verified" | "suspended";
  approved_at?: string | null;
}

export interface TeacherApplicationStatusResponse {
  application?: TeacherApplication | null;
  teacher_profile?: TeacherProfileSummary | null;
}

export type TeacherAssignmentStatus = "pending" | "active" | "declined" | "revoked";

export interface TeacherAssignmentItem {
  id: string;
  teacher_id: string;
  student_id: string;
  school_id?: string | null;
  requested_by: string;
  status: TeacherAssignmentStatus;
  accepted_at?: string | null;
  ended_at?: string | null;
  created_at: string;
  updated_at: string;
  student_display_name?: string | null;
  student_grade_level?: string | null;
  student_curriculum?: string | null;
  teacher_display_name?: string | null;
  teacher_subjects: string[];
  teacher_professional_bio?: string | null;
  school_name?: string | null;
}

export interface TeacherAssignmentListResponse {
  items: TeacherAssignmentItem[];
  total: number;
}

export interface TeacherLearnerProgressResponse {
  student_id: string;
  quiz_attempts: number;
  quiz_average_accuracy_percent: number;
  study_tasks_completed: number;
  study_tasks_total: number;
  study_tasks_completion_percent: number;
  upcoming_study_tasks: number;
  last_activity_at?: string | null;
}

export interface AdminTeacherApplication extends TeacherApplication {
  user_id: string;
  user_email?: string | null;
  user_display_name?: string | null;
}

export interface AdminTeacherApplicationListResponse {
  items: AdminTeacherApplication[];
  total: number;
}

export interface AdminSchool {
  id: string;
  name: string;
  slug: string;
  contact_email?: string | null;
  website?: string | null;
  address?: string | null;
  country: string;
  status: "pending" | "verified" | "rejected" | "suspended";
  created_by?: string | null;
  reviewed_at?: string | null;
  review_note?: string | null;
}

export interface AdminSchoolListResponse {
  items: AdminSchool[];
  total: number;
}

export type SchoolMembershipStatus = "pending" | "active" | "rejected" | "revoked";

export interface VerifiedSchool {
  id: string;
  name: string;
  country: string;
  address?: string | null;
}

export interface VerifiedSchoolListResponse {
  items: VerifiedSchool[];
  total: number;
}

export interface StudentSchoolMembership {
  id: string;
  school_id: string;
  school_name: string;
  country: string;
  status: SchoolMembershipStatus;
  requested_at: string;
  reviewed_at?: string | null;
  review_note?: string | null;
}

export interface AdminStudentSchoolMembership extends StudentSchoolMembership {
  student_id: string;
  student_email: string;
  student_display_name: string;
  grade_level?: string | null;
  curriculum?: string | null;
}

export interface AdminStudentSchoolMembershipListResponse {
  items: AdminStudentSchoolMembership[];
  total: number;
}

export interface TeacherSchoolRosterItem {
  student_id: string;
  display_name: string;
  grade_level?: string | null;
  curriculum?: string | null;
}

export interface TeacherSchoolRosterResponse {
  school_id: string;
  school_name: string;
  students: TeacherSchoolRosterItem[];
  total: number;
}

export interface AdminUserListResponse {
  users: AdminUserItem[];
  total: number;
}

export interface AdminAuditLogItem {
  id: string;
  actor_id?: string | null;
  action: string;
  subject_id?: string | null;
  request_id?: string | null;
  metadata: Record<string, string | number | boolean | null>;
  created_at: string;
}

export interface AdminAuditLogListResponse {
  items: AdminAuditLogItem[];
  total: number;
}

export interface AdminNotificationHealthResponse {
  pending_outbox_events: number;
  due_outbox_events: number;
  failed_outbox_events: number;
  oldest_pending_at?: string | null;
  processed_outbox_events_24h: number;
  failed_email_deliveries_24h: number;
  last_email_failure_at?: string | null;
}

export interface AdminDailyActivityItem {
  date: string;
  new_users: number;
  conversations: number;
  messages: number;
  quiz_attempts: number;
  completed_study_items: number;
}

export interface AdminPlatformReportResponse {
  period_days: number;
  totals: AdminDailyActivityItem;
  daily: AdminDailyActivityItem[];
  pending_teacher_applications: number;
  pending_school_memberships: number;
}

export interface AdminAccountDeletionStatus {
  event_id: string | null;
  status: string;
  stage: string | null;
  attempts: number;
  requested_at: string | null;
  next_attempt_at: string | null;
  completed_at: string | null;
  last_error_category: string | null;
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
  status: string;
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
  | {
      type: "billing-estimate";
      estimatedCredits: number;
      includedCredits: number;
      purchasedCredits: number;
      maxOperationCredits: number | null;
    }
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
  const parsed = parseSseLine(rawLine);
  if (!parsed) return false;
  if (parsed.done) {
    onEvent({ type: "done" });
    return true;
  }
  if (parsed.event) onEvent(parsed.event as StreamEvent);
  return false;
}

let onUnauthorizedHandler: (() => void) | null = null;
let onTokenRefreshedHandler: ((accessToken: string) => void) | null = null;
let onNetworkStatusHandler: ((offline: boolean) => void) | null = null;

export function setOnUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorizedHandler = fn;
}

export function setOnTokenRefreshedHandler(fn: ((accessToken: string) => void) | null) {
  onTokenRefreshedHandler = fn;
}

export function setOnNetworkStatusHandler(fn: ((offline: boolean) => void) | null) {
  onNetworkStatusHandler = fn;
}

function getCachePrefixForMutation(path: string): string | undefined {
  const match = /^(\/v1\/[^/?]+)/.exec(path);
  return match ? match[1] : undefined;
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
  const parsed = parseApiErrorBody(raw, status, retryAfterHeader);
  return new ApiClientError(
    status,
    parsed.message,
    parsed.code,
    parsed.retryAfter,
    parsed.requestId,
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
    path !== "/v1/settings/deletion-status" &&
    path !== "/v1/payments" &&
    path !== "/v1/rate-limits/status";

  if (cacheableGet) {
    const cached = GET_CACHE.get(cacheKey);
    if (cached && cached.expiresAt > Date.now()) return cached.data as T;
    const inFlight = IN_FLIGHT_GETS.get(cacheKey);
    if (inFlight) return inFlight as Promise<T>;
  } else if (method !== "GET") {
    clearApiCache(getCachePrefixForMutation(path));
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
        onNetworkStatusHandler?.(true);
        throw new ApiClientError(408, "Request timed out. Please try again.");
      }
      onNetworkStatusHandler?.(true);
      throw new ApiClientError(0, "Network error. Please check your connection and try again.");
    } finally {
      clearTimeout(timeout);
      init.signal?.removeEventListener("abort", abortFromCaller);
    }

    onNetworkStatusHandler?.(false);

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

function uploadMultipart<T>(
  path: string,
  token: string,
  form: FormData,
  onProgress?: (progress: number) => void,
): Promise<T> {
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
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) {
          onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)));
        }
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

  requestGuardianConsent(token: string, guardianEmail: string) {
    return requestJson<{ status: string; message: string }>(
      "/v1/auth/guardian-consent/request",
      token,
      {
        method: "POST",
        body: JSON.stringify({ guardian_email: guardianEmail }),
      },
    );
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

  async listMessages(token: string, threadId: string, limit = 50, offset = 0, beforeId?: string) {
    const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (beforeId) query.set("before_id", beforeId);
    const raw = await requestJson<{
      messages?: Array<Record<string, unknown>>;
      items?: Array<Record<string, unknown>>;
      total?: number;
    }>(`/v1/threads/${threadId}/messages?${query.toString()}`, token);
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

  renewChatAttachmentUrl(token: string, fileId: string) {
    return requestJson<{ url: string; expires_in_seconds: number }>(
      `/v1/chat/attachments/${encodeURIComponent(fileId)}/url`,
      token,
    );
  },

  async uploadChatAttachment(
    token: string,
    file: { uri: string; name: string; type: string },
    onProgress?: (progress: number) => void,
  ) {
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
    }>("/v1/chat/attachments/upload", token, form, onProgress);
  },

  streamChatMessage(
    token: string,
    threadId: string,
    payload: {
      messages: Array<{ role: "user" | "assistant" | "system"; content: string }>;
      is_retry?: boolean;
      attachment_url?: string | null;
      attachment_filename?: string | null;
      attachment_content_type?: string | null;
      attachments?: Array<{
        file_id?: string | null;
        url?: string | null;
        filename?: string | null;
        content_type?: string | null;
      }>;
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
            if (res.status === 401) {
              clearApiCache();
              await clearStoredToken();
              onUnauthorizedHandler?.();
              onEvent({ type: "done" });
              return;
            }
          } else {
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
        let receivedDoneFrame = false;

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
            if (dispatchSseLine(rawLine, onEvent)) {
              receivedDoneFrame = true;
              return;
            }
          }
        }
        buffer += decoder.decode();
        if (buffer.trim() && dispatchSseLine(buffer, onEvent)) {
          receivedDoneFrame = true;
          return;
        }
        const incompleteStreamError = getIncompleteStreamError(receivedDoneFrame);
        if (incompleteStreamError) {
          onEvent({ type: "error", errorText: incompleteStreamError });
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

  uploadNote(
    token: string,
    file: { uri: string; name: string; type: string },
    title?: string,
    onProgress?: (progress: number) => void,
  ) {
    const form = new FormData();
    form.append("file", {
      uri: file.uri,
      name: file.name,
      type: file.type,
    } as unknown as Blob);
    if (title) form.append("title", title);
    return uploadMultipart<NoteItem>("/v1/notes/upload", token, form, onProgress);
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
      usage_available: boolean;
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
    payload: { attempt_id: string; question_id: string; selected_index: number },
  ) {
    return requestJson<QuizAnswerFeedback>(`/v1/quizzes/${quizId}/answers/check`, token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  submitQuizAttempt(
    token: string,
    quizId: string,
    attemptId: string,
    answers: { question_id: string; selected_index: number; topic?: string }[],
  ) {
    return requestJson<QuizAttemptResponse>(`/v1/quizzes/${quizId}/attempts`, token, {
      method: "POST",
      body: JSON.stringify({ attempt_id: attemptId, answers }),
    });
  },

  deleteQuiz(token: string, quizId: string) {
    return requestJson<void>(`/v1/quizzes/${quizId}`, token, {
      method: "DELETE",
    });
  },

  // ── Planner & Spaced Repetition ────────────────────────────────────────────
  listStudyPlans(token: string, limit = 20, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return requestJson<{ plans: StudyPlanResponse[]; total: number }>(
      `/v1/study-plans?${qs.toString()}`,
      token,
    );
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
  getAIMonthlySpendStatus(token: string) {
    return requestJson<AIMonthlySpendStatus>("/v1/me/ai-spend", token);
  },

  getAIUsageHistory(token: string, limit = 50, offset = 0) {
    return requestJson<AIUsageHistoryItem[]>(
      `/v1/me/ai-usage?limit=${limit}&offset=${offset}`,
      token,
    );
  },

  getWallet(token: string) {
    return requestJson<WalletBalanceResponse>("/v1/payments/wallet", token);
  },

  listPlans(token: string) {
    return requestJson<PlanDetailsResponse[]>("/v1/payments/plans", token);
  },

  async getRateLimits(token: string): Promise<RateLimitStatusResponse> {
    const status = await requestJson<RateLimitApiResponse>("/v1/rate-limits/status", token);
    return normalizeRateLimitStatus(status);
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

  listMyPayments(token: string, limit = 20, offset = 0) {
    return requestJson<{
      items: PaymentHistoryItem[];
      total: number;
      limit: number;
      offset: number;
    }>(`/v1/payments?limit=${limit}&offset=${offset}`, token);
  },

  listStudentEscalations(token: string, limit = 50, offset = 0) {
    return requestJson<{ items: StudentEscalationItem[]; total: number }>(
      `/v1/student/escalations?limit=${limit}&offset=${offset}`,
      token,
    );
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
    payload: {
      pedagogy?: Partial<PedagogicalSettings>;
      consent?: Partial<ConsentSettings>;
      custom_preferences?: Record<string, unknown>;
    },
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

  createAccountExportArchiveLink(token: string) {
    return requestJson<{ download_path: string; expires_in_seconds: number }>(
      "/v1/settings/export/archive-link",
      token,
      { method: "POST" },
    );
  },

  requestAccountDeletion(token: string) {
    return requestJson<{ message?: string }>("/v1/settings/request-deletion", token, {
      method: "POST",
    });
  },

  confirmAccountDeletion(token: string, otp: string) {
    return requestJson<{ deleted?: boolean; message?: string; status_token?: string | null }>(
      "/v1/settings/confirm-deletion",
      token,
      {
        method: "POST",
        body: JSON.stringify({ otp }),
      },
    );
  },

  getAccountDeletionStatus(statusToken: string) {
    return requestJson<{
      status: string;
      stage: string | null;
      attempts: number;
      requested_at?: string | null;
      next_attempt_at?: string | null;
      completed_at?: string | null;
      last_error_category?: string | null;
    }>("/v1/settings/deletion-status", null, {
      headers: { "X-Deletion-Status-Token": statusToken },
    });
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

  listTeacherAssignments(token: string, status = "all", limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status !== "all") qs.set("status", status);
    return requestJson<TeacherAssignmentListResponse>(
      `/v1/teacher/assignments?${qs.toString()}`,
      token,
    );
  },

  listTeacherLearners(token: string, limit = 100, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return requestJson<TeacherAssignmentListResponse>(
      `/v1/teacher/learners?${qs.toString()}`,
      token,
    );
  },

  getTeacherLearnerProgress(token: string, studentId: string) {
    return requestJson<TeacherLearnerProgressResponse>(
      `/v1/teacher/learners/${encodeURIComponent(studentId)}/progress`,
      token,
    );
  },

  createTeacherAssignment(token: string, studentEmail: string) {
    return requestJson<TeacherAssignmentItem>("/v1/teacher/assignments", token, {
      method: "POST",
      body: JSON.stringify({ student_email: studentEmail }),
    });
  },

  createTeacherAssignmentByStudent(token: string, studentId: string) {
    return requestJson<TeacherAssignmentItem>("/v1/teacher/assignments", token, {
      method: "POST",
      body: JSON.stringify({ student_id: studentId }),
    });
  },

  listTeacherSchoolRoster(token: string, search?: string, limit = 100, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) qs.set("search", search.trim());
    return requestJson<TeacherSchoolRosterResponse>(
      "/v1/teacher/school/roster?" + qs.toString(),
      token,
    );
  },

  revokeTeacherAssignment(token: string, assignmentId: string) {
    return requestJson<TeacherAssignmentItem>(
      `/v1/teacher/assignments/${assignmentId}/revoke`,
      token,
      { method: "POST" },
    );
  },

  listStudentTeacherAssignments(token: string, status = "all", limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status !== "all") qs.set("status", status);
    return requestJson<TeacherAssignmentListResponse>(
      `/v1/student/teacher-assignments?${qs.toString()}`,
      token,
    );
  },

  respondToTeacherAssignment(token: string, assignmentId: string, status: "active" | "declined") {
    return requestJson<TeacherAssignmentItem>(
      `/v1/student/teacher-assignments/${assignmentId}`,
      token,
      {
        method: "PATCH",
        body: JSON.stringify({ status }),
      },
    );
  },

  endStudentTeacherAssignment(token: string, assignmentId: string) {
    return requestJson<TeacherAssignmentItem>(
      `/v1/student/teacher-assignments/${assignmentId}/end`,
      token,
      { method: "POST" },
    );
  },

  listVerifiedSchools(token: string, search?: string, limit = 100, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) qs.set("search", search.trim());
    return requestJson<VerifiedSchoolListResponse>("/v1/student/schools?" + qs.toString(), token);
  },

  listStudentSchoolMemberships(token: string) {
    return requestJson<{ items: StudentSchoolMembership[] }>(
      "/v1/student/school-memberships",
      token,
    );
  },

  requestStudentSchoolMembership(token: string, schoolId: string) {
    return requestJson<StudentSchoolMembership>("/v1/student/school-memberships", token, {
      method: "POST",
      body: JSON.stringify({ school_id: schoolId }),
    });
  },

  withdrawStudentSchoolMembership(token: string, membershipId: string) {
    return requestJson<StudentSchoolMembership>(
      "/v1/student/school-memberships/" + membershipId + "/withdraw",
      token,
      { method: "POST" },
    );
  },

  getTeacherApplicationStatus(token: string) {
    return requestJson<TeacherApplicationStatusResponse>("/v1/teacher/application", token);
  },

  listTeacherSchools(token: string, search?: string) {
    const query = search?.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    return requestJson<TeacherSchoolListResponse>(`/v1/teacher/schools${query}`, token);
  },

  submitTeacherApplication(token: string, payload: TeacherApplicationPayload) {
    return requestJson<TeacherApplication>("/v1/teacher/applications", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  updateTeacherApplication(token: string, id: string, payload: TeacherApplicationUpdatePayload) {
    return requestJson<TeacherApplication>(`/v1/teacher/applications/${id}`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  withdrawTeacherApplication(token: string, id: string) {
    return requestJson<TeacherApplication>(`/v1/teacher/applications/${id}/withdraw`, token, {
      method: "POST",
    });
  },

  // ── Admin Workspace ────────────────────────────────────────────────────────
  getAdminStats(token: string) {
    return requestJson<AdminStatsResponse>("/v1/admin/stats", token);
  },

  listAdminTeacherApplications(token: string, status = "pending", limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status && status !== "all") qs.set("status", status);
    return requestJson<AdminTeacherApplicationListResponse>(
      `/v1/admin/teachers/applications?${qs.toString()}`,
      token,
    );
  },

  reviewAdminTeacherApplication(
    token: string,
    id: string,
    payload: { status: "approved" | "rejected" | "needs_information"; review_note?: string },
  ) {
    return requestJson<AdminTeacherApplication>(`/v1/admin/teachers/applications/${id}`, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listAdminTeacherSchools(token: string, status = "pending", limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status && status !== "all") qs.set("status", status);
    return requestJson<AdminSchoolListResponse>(
      `/v1/admin/teachers/schools?${qs.toString()}`,
      token,
    );
  },

  createAdminSchool(
    token: string,
    payload: {
      name: string;
      contact_email?: string | null;
      country?: string;
      status?: "verified" | "pending";
    },
  ) {
    return requestJson<AdminSchool>("/v1/admin/teachers/schools", token, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  reviewAdminTeacherSchool(
    token: string,
    id: string,
    payload: { status: "verified" | "rejected" | "suspended"; review_note?: string },
  ) {
    return requestJson<AdminSchool>("/v1/admin/teachers/schools/" + id, token, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  },

  listAdminStudentSchoolMemberships(token: string, status = "pending", limit = 100, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status && status !== "all") qs.set("status", status);
    return requestJson<AdminStudentSchoolMembershipListResponse>(
      "/v1/admin/teachers/school-memberships?" + qs.toString(),
      token,
    );
  },

  reviewAdminStudentSchoolMembership(
    token: string,
    id: string,
    payload: { status: "active" | "rejected"; review_note?: string },
  ) {
    return requestJson<AdminStudentSchoolMembership>(
      "/v1/admin/teachers/school-memberships/" + id,
      token,
      { method: "PATCH", body: JSON.stringify(payload) },
    );
  },

  requestAdminAccountDeletion(token: string, userId: string, reason: string) {
    return requestJson<{ status: string; message: string }>(
      `/v1/admin/account-lifecycle/users/${userId}/request-deletion`,
      token,
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      },
    );
  },

  listAdminUsers(token: string, search?: string, limit = 50, offset = 0) {
    const qs = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (search?.trim()) qs.set("search", search.trim());
    return requestJson<AdminUserListResponse>(`/v1/admin/users?${qs.toString()}`, token);
  },

  updateAdminUserStatus(
    token: string,
    userId: string,
    status: "active" | "suspended",
    reason: string,
  ) {
    return requestJson<{
      user_id: string;
      previous_status: string;
      new_status: string;
      revoked_assignments: number;
      revoked_memberships: number;
      updated_at: string;
    }>(`/v1/admin/users/${userId}/status`, token, {
      method: "PATCH",
      body: JSON.stringify({ status, reason }),
    });
  },

  getAdminActivityReport(token: string, days = 30) {
    const params = new URLSearchParams({ days: String(days) });
    return requestJson<AdminPlatformReportResponse>(
      `/v1/admin/reports/activity?${params.toString()}`,
      token,
    );
  },

  getAdminNotificationHealth(token: string) {
    return requestJson<AdminNotificationHealthResponse>("/v1/admin/notification-health", token);
  },

  listAdminAuditLogs(
    token: string,
    params?: {
      action?: string;
      actor_id?: string;
      subject_id?: string;
      limit?: number;
      offset?: number;
    },
  ) {
    const qs = new URLSearchParams();
    if (params?.action) qs.set("action", params.action);
    if (params?.actor_id) qs.set("actor_id", params.actor_id);
    if (params?.subject_id) qs.set("subject_id", params.subject_id);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    return requestJson<AdminAuditLogListResponse>(
      `/v1/admin/audit-logs${qs.toString() ? `?${qs.toString()}` : ""}`,
      token,
    );
  },

  getAdminAccountDeletionStatus(token: string, userId: string) {
    return requestJson<AdminAccountDeletionStatus>(
      `/v1/admin/account-lifecycle/users/${encodeURIComponent(userId)}/deletion-status`,
      token,
    );
  },

  retryAdminAccountDeletion(token: string, eventId: string, reason: string) {
    return requestJson<{ status: string; message: string }>(
      `/v1/admin/account-lifecycle/jobs/${encodeURIComponent(eventId)}/retry`,
      token,
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      },
    );
  },

  updateAdminUserRole(
    token: string,
    userId: string,
    role: "student" | "teacher" | "admin",
    reason: string,
  ) {
    return requestJson<AdminUserItem>(`/v1/admin/users/${userId}/role`, token, {
      method: "PATCH",
      body: JSON.stringify({ role, reason }),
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
