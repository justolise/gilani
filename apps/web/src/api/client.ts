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
export type SendMessageRequest = {
  messages: components["schemas"]["ChatMessageInput"][];
  model?: string | null;
  is_retry: boolean;
  attachment_url?: string | null;
  attachment_filename?: string | null;
  attachment_content_type?: string | null;
  attachments?: Array<{
    file_id?: string | null;
    url?: string | null;
    filename?: string | null;
    content_type?: string | null;
  }>;
};
export type FeedbackRequest = components["schemas"]["FeedbackRequest"];
export type FeedbackResponse = components["schemas"]["FeedbackResponse"];
export type EscalationRequest = components["schemas"]["EscalationRequest"];
export type EscalationResponse = components["schemas"]["EscalationResponse"];
export type NoteResponse = components["schemas"]["NoteResponse"];
export type NoteListResponse = components["schemas"]["NoteListResponse"];
export type NoteUploadResponse = components["schemas"]["NoteUploadResponse"];

export interface EditMessageRequest {
  content: string;
}

export interface EditMessageResponse {
  edited_message: MessageResponse;
  deleted_subsequent_count: number;
}

export interface ChatAttachmentUploadResponse {
  file_id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  url: string;
  expires_in_seconds: number;
}

export interface CompleteProfileRequest {
  display_name: string;
  curriculum?: string;
  grade_level?: string;
  age_confirmed_18_plus: boolean;
}

export interface PedagogicalSettings {
  tutor_tone: string;
  tutor_style: string;
  tutor_depth: string;
  latex_auto_render?: boolean;
  code_execution_enabled?: boolean;
}

export interface ConsentSettings {
  disclaimer_accepted: boolean;
  cookie_consent: boolean;
  cookie_categories: string[];
  analytics_consent: boolean;
}

export interface SettingsResponse {
  user_id: string;
  pedagogy: PedagogicalSettings;
  consent?: ConsentSettings;
  custom_preferences?: Record<string, unknown>;
}

export interface SettingsUpdateRequest {
  pedagogy?: Partial<PedagogicalSettings>;
  consent?: Partial<ConsentSettings>;
  custom_preferences?: Record<string, unknown>;
}

// ─── Domain response interfaces (aligned with FastAPI Pydantic schemas) ─────

export interface QuizQuestionItem {
  id: string;
  question: string;
  options: string[];
  difficulty?: string;
  topic?: string;
}

export interface QuizAnswerFeedback {
  question_id: string;
  selected_index: number;
  correct_index: number;
  correct: boolean;
  correct_answer: string;
  explanation: string;
  topic: string;
}

export interface QuizResponse {
  id: string;
  user_id: string;
  topic: string;
  difficulty: string;
  questions: QuizQuestionItem[];
  created_at?: string | null;
}

export interface QuizListResponse {
  quizzes: QuizResponse[];
  total: number;
}

export interface QuizFormOptionsResponse {
  plan: string;
  usage_available: boolean;
  max_questions: number;
  difficulties: string[];
  quizzes_used_today: number;
  quizzes_max_today: number;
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

export interface QuizTopicProgress {
  topic: string;
  questions_answered: number;
  correct_answers: number;
  accuracy: number;
  needs_review: boolean;
}

export interface QuizRecentAttempt {
  quiz_id: string;
  topic: string;
  score: number;
  total: number;
  created_at?: string | null;
}

export interface QuizProgressResponse {
  attempts_count: number;
  average_score: number | null;
  latest_score: number | null;
  questions_answered: number;
  correct_answers: number;
  topic_performance: QuizTopicProgress[];
  recent_attempts: QuizRecentAttempt[];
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

export interface RevisionScheduleResponse {
  due_count: number;
  items: RevisionScheduleItem[];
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
  user_id: string;
  goal: string;
  exam_date?: string | null;
  items: StudyPlanItem[];
  created_at?: string | null;
}

export interface StudyPlanListResponse {
  plans: StudyPlanResponse[];
  total: number;
}

export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  type: string;
  read: boolean;
  link?: string | null;
  created_at?: string | null;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  unread_count: number;
}

export interface PushSubscriptionPayload {
  endpoint: string;
  expirationTime?: number | null;
  keys: {
    p256dh: string;
    auth: string;
  };
}

export interface WalletBalanceResponse {
  balance_tokens: number;
  purchased_credits: number;
  included_credits_remaining: number;
  billing_hold: boolean;
  included_period_end?: string | null;
  active_plan: string;
  plan_expires_at?: string | null;
}

export interface AIUsageHistoryItem {
  operation_id: string;
  created_at: string;
  task_type: string;
  display_name: string | null;
  status: string;
  usage_source: string;
  input_tokens: number;
  output_tokens: number;
  cached_input_tokens: number;
  reasoning_tokens: number;
  total_tokens: number;
  quoted_customer_charge_credits: number | null;
  quoted_customer_charge_exact: string | null;
}

export interface AIModelItem {
  id: string;
  provider_key: string;
  model_key: string;
  display_name: string;
  supported_tasks: string[];
  capabilities: Record<string, unknown>;
  context_window_tokens: number | null;
  max_output_tokens: number | null;
  enabled: boolean;
  routing_priority: number;
  metadata: Record<string, unknown>;
  active_price_version?: AIModelPriceItem | null;
}

export interface AIModelPriceItem {
  id: string;
  model_id: string;
  version: number;
  currency: string;
  input_usd_per_million: string;
  output_usd_per_million: string;
  cached_input_usd_per_million: string | null;
  reasoning_usd_per_million: string | null;
  cache_write_usd_per_million: string | null;
  audio_input_usd_per_million: string | null;
  audio_input_credits_per_million: string | null;
  audio_usd_per_minute: string | null;
  audio_credits_per_minute: string | null;
  audio_input_usd_per_minute?: string | null;
  audio_output_usd_per_minute?: string | null;
  audio_input_credits_per_minute?: string | null;
  audio_output_credits_per_minute?: string | null;
  input_credits_per_million: string | null;
  output_credits_per_million: string | null;
  cached_input_credits_per_million: string | null;
  reasoning_credits_per_million: string | null;
  cache_write_credits_per_million: string | null;
  effective_from: string;
  effective_to: string | null;
  source_reference: string | null;
}

export type AIRoutingTaskType =
  | "chat"
  | "quiz_generation"
  | "study_plan_generation"
  | "thread_title"
  | "rag_query_embedding"
  | "quiz_rag_embedding"
  | "note_embedding"
  | "audio_transcription";

export interface AIRoutingPolicyItem {
  id: string;
  task_type: AIRoutingTaskType;
  plan_key: string;
  primary_model_id: string;
  fallback_model_ids: string[];
  allow_fallback: boolean;
  max_input_tokens: number | null;
  max_output_tokens: number | null;
  max_operation_cost_usd: string | null;
  max_operation_credits: number | null;
  version: number;
  enabled: boolean;
  created_by: string | null;
  updated_by: string | null;
  created_at: string;
  updated_at: string;
}

export interface AIRoutingPolicyPayload {
  task_type: AIRoutingTaskType;
  plan_key: string;
  primary_model_id: string;
  fallback_model_ids: string[];
  allow_fallback: boolean;
  max_input_tokens: number | null;
  max_output_tokens: number | null;
  max_operation_cost_usd: string | null;
  max_operation_credits: number | null;
  enabled: boolean;
}

export interface AIPlanEntitlement {
  plan_key: string;
  monthly_included_credits: number;
  max_operation_credits: number;
  monthly_credit_spend_cap: number | null;
  enabled: boolean;
  billing_enabled: boolean;
}

export interface AIUsageReportRow {
  provider_key: string;
  model_key: string;
  task_type: string;
  call_count: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  provider_cost_usd: string | null;
  customer_charge_credits: number | null;
}

export interface AIProviderSpendLimit {
  provider_key: "*" | "gemini" | "openai" | "anthropic" | "groq";
  monthly_limit_usd: string;
  enabled: boolean;
  updated_at: string;
}

export interface AIProviderSpendLimitPayload {
  monthly_limit_usd: string;
  enabled: boolean;
}

export interface AIProviderInvoiceLineImport {
  model_key: string;
  line_reference?: string | null;
  reported_cost_usd: string;
}

export interface AIProviderInvoiceImportPayload {
  provider_key: "gemini" | "openai" | "anthropic" | "groq";
  invoice_reference: string;
  period_start: string;
  period_end: string;
  source_reference?: string | null;
  lines: AIProviderInvoiceLineImport[];
}

export interface AIProviderInvoice {
  id: string;
  provider_key: string;
  invoice_reference: string;
  period_start: string;
  period_end: string;
  currency: string;
  total_reported_cost_usd: string;
  line_count: number;
  source_reference: string | null;
  created_at: string;
}

export interface AIProviderInvoiceReconciliationLine {
  model_key: string;
  reported_cost_usd: string;
  metered_cost_usd: string;
  variance_usd: string | null;
  usage_event_count: number;
  unpriced_usage_event_count: number;
  status: "matched" | "variance" | "incomplete";
}

export interface AIProviderInvoiceReconciliation {
  invoice: AIProviderInvoice;
  lines: AIProviderInvoiceReconciliationLine[];
  metered_total_usd: string;
  unpriced_usage_event_count: number;
  status: "matched" | "variance" | "incomplete";
}

export interface AIReservationReviewItem {
  id: string;
  operation_id: string;
  user_id: string;
  plan_key: string;
  reserved_credits: number;
  settled_credits: number;
  unpaid_credits: number;
  usage_event_count: number;
  status: string;
  expires_at: string;
  created_at: string;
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
  topup_tokens_per_kes: number;
  topup_min_kes: number;
  topup_non_expiring?: boolean;
  topup_non_refundable?: boolean;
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
  checkout_request_id?: string | null;
  provider_receipt?: string | null;
  created_at: string;
  updated_at: string;
}

export type RateLimitAction = "messages" | "quizzes" | "planners" | "notes";

export interface RateLimitStatusResponse {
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

export interface AdminTeacherApplication extends TeacherApplication {
  user_id: string;
  user_email?: string | null;
  user_display_name?: string | null;
}

export interface AdminTeacherApplicationListResponse {
  items: AdminTeacherApplication[];
  total: number;
}

export interface AdminTeacherApplicationReviewPayload {
  status: "approved" | "rejected" | "needs_information";
  review_note?: string;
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

export interface AdminSchoolReviewPayload {
  status: "verified" | "rejected" | "suspended";
  review_note?: string;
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

export interface AdminStudentSchoolMembershipReviewPayload {
  status: "active" | "rejected";
  review_note?: string;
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

export interface TeacherEscalationItem {
  id: string;
  conversation_id: string;
  user_id: string;
  student_display_name: string;
  reviewer_id?: string | null;
  status: "pending" | "in_review" | "resolved" | "closed";
  reason?: string | null;
  created_at: string;
  resolved_at?: string | null;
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

export type TeacherAssignmentCreatePayload =
  { student_email: string; student_id?: never } | { student_id: string; student_email?: never };

export interface TeacherAssignmentRespondPayload {
  status: "active" | "declined";
}

export interface AdminUserProfile {
  user_id: string;
  display_name?: string | null;
  email?: string | null;
  curriculum?: string | null;
  grade_level?: string | null;
  role: "student" | "teacher" | "admin";
  status: string;
  plan_key?: string;
  conversation_count: number;
  created_at: string;
}

export interface AdminUserListResponse {
  users: AdminUserProfile[];
  total: number;
}

export interface UpdateUserStatusRequest {
  status: "active" | "suspended";
  reason: string;
}

export interface UpdateUserStatusResponse {
  user_id: string;
  previous_status: string;
  new_status: string;
  revoked_assignments: number;
  revoked_memberships: number;
  updated_at: string;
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

export interface UpdateUserRoleRequest {
  role: "student" | "teacher" | "admin";
  reason: string;
}

export interface UpdateUserRoleResponse {
  user_id: string;
  previous_role: string;
  new_role: string;
  updated_at: string;
}

export interface UpdateUserPlanRequest {
  plan_key: "free" | "pro";
  duration_days?: number;
}

export interface UpdateUserPlanResponse {
  user_id: string;
  plan_key: string;
  expires_at?: string | null;
  updated_at: string;
}

export interface AdminPlatformStats {
  total_conversations: number;
  total_messages: number;
  total_notes: number;
  total_escalations: number;
  open_escalations: number;
}

export type PaymentHistoryItem = components["schemas"]["PaymentHistoryItem"];
export type PaymentHistoryResponse = components["schemas"]["PaymentHistoryResponse"];
export type StudentEscalationItemResponse = components["schemas"]["StudentEscalationItemResponse"];
export type StudentEscalationListResponse = components["schemas"]["StudentEscalationListResponse"];
export type AIMonthlySpendStatus = components["schemas"]["AIMonthlySpendStatus"];
export type AdminSchoolCreateRequest = components["schemas"]["AdminSchoolCreateRequest"];

export interface AdminEscalationItem {
  id: string;
  conversation_id: string;
  user_id: string;
  user_display_name?: string | null;
  reason?: string | null;
  status: string;
  reviewer_id?: string | null;
  created_at: string;
}

export interface AdminPaymentItem {
  id: string;
  user_id: string;
  user_display_name?: string | null;
  amount_kes: number;
  plan_key?: string | null;
  status: string;
  provider_receipt?: string | null;
  created_at: string;
}

export interface AdminPaymentPriceVersion {
  id: string;
  plan_key: "pro" | "topup";
  version: number;
  currency: string;
  amount_kes: number | null;
  tokens_per_kes: number | null;
  minimum_amount_kes: number | null;
  effective_from: string;
  effective_to: string | null;
  source_reference: string | null;
  created_by: string | null;
  created_at: string;
}

export interface AdminPaymentPriceVersionCreate {
  plan_key: "pro" | "topup";
  amount_kes: number | null;
  tokens_per_kes: number | null;
  minimum_amount_kes: number | null;
  effective_from?: string | null;
  source_reference?: string | null;
  change_reason: string;
}

export interface AdminPaymentPriceVersionListResponse {
  items: AdminPaymentPriceVersion[];
  total: number;
}

export interface AdminRateLimitItem {
  action: string;
  limit: number;
  used: number;
  remaining: number;
  resets_in_seconds: number;
}

export interface AdminUserRateLimitsResponse {
  user_id: string;
  plan: string;
  quotas: AdminRateLimitItem[];
}

export interface AdminContactMessageItem {
  id: string;
  name: string;
  email: string;
  message: string;
  created_at: string;
}

export interface AdminNewsletterSubscriberItem {
  id: string;
  email: string;
  subscribed: boolean;
  created_at: string;
}

export interface AdminFeedbackItem {
  id: string;
  message_id: string;
  user_id: string;
  user_display_name?: string | null;
  user_email?: string | null;
  rating: number;
  comment?: string | null;
  created_at: string;
}

export interface DependencyHealthResponse {
  status: string;
  dependencies: Record<string, string>;
}

export interface AdminBroadcastRequest {
  audience: "notifications" | "weekly_digest" | "all_subscribed";
  title: string;
  body: string;
  link?: string;
  send_email?: boolean;
  send_newsletter_email?: boolean;
  send_push?: boolean;
  send_in_app?: boolean;
}

export interface AdminBroadcastResponse {
  ok: boolean;
  audience: string;
  recipients_count: number;
  emails_sent: number;
  newsletter_emails_sent: number;
  newsletter_emails_failed: number;
  newsletter_failure_reasons: Record<string, number>;
  push_sent: number;
  push_failed: number;
  push_failure_reasons: Record<string, number>;
  in_app_created: number;
}

export interface StuckPaymentItem {
  id: string;
  user_id: string;
  user_display_name?: string | null;
  user_email?: string | null;
  amount_kes: number;
  plan_key?: string | null;
  checkout_request_id?: string | null;
  created_at: string;
}

export interface StuckPaymentsResponse {
  ok: boolean;
  stuck_count: number;
  payments: StuckPaymentItem[];
}

export interface ResourceSourceMetadata {
  jurisdiction?: string;
  awarding_body?: string;
  qualification?: string;
  pathway?: string;
  assessment_type?: string;
  learning_outcome?: string;
  syllabus_edition?: string;
  effective_date?: string;
  source_class?: "official_curriculum" | "approved_learning_resource" | "academic_source";
  source_url?: string;
}

export interface LearningResource {
  id: string;
  title: string;
  description: string | null;
  topic: string | null;
  module: string | null;
  curriculum: string;
  subject: string;
  level: string | null;
  resource_type: string;
  academic_year: number | null;
  language: string;
  publication_status: "draft" | "published" | "archived";
  access_type: "public" | "restricted";
  redistribution_allowed: boolean;
  license_name: string | null;
  license_url: string | null;
  source_attribution: string | null;
  source_metadata: ResourceSourceMetadata;
  file_name: string;
  content_type: string;
  file_size_bytes: number;
  created_at: string;
}

export interface LearningResourceList {
  items: LearningResource[];
  total: number;
  limit: number;
  offset: number;
}

export interface ResourceUploadPayload {
  file: File;
  title: string;
  curriculum: string;
  subject: string;
  level: string;
  resource_type: string;
  description?: string;
  topic?: string;
  module?: string;
  academic_year?: number;
  language: string;
  access_type: "public" | "restricted";
  license_name?: string;
  license_url?: string;
  source_attribution?: string;
  source_metadata?: ResourceSourceMetadata;
  redistribution_allowed: boolean;
}

export interface ResourceUpdatePayload {
  title?: string;
  description?: string | null;
  topic?: string | null;
  module?: string | null;
  curriculum?: string;
  subject?: string;
  level?: string | null;
  resource_type?: string;
  academic_year?: number | null;
  language?: string;
  access_type?: "public" | "restricted";
  publication_status?: "draft" | "published" | "archived";
  license_name?: string | null;
  license_url?: string | null;
  source_attribution?: string | null;
  source_metadata?: ResourceSourceMetadata;
  redistribution_allowed?: boolean;
}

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
    // Never expose backend-provided messages through Error.message.
    super("The request could not be completed.");
    this.name = "ApiClientError";
    this.status = status;
    this.code = detail.code;
    this.requestId = detail.request_id;
  }
}

// ─── SSE streaming types ─────────────────────────────────────────────────────

export type SseDeltaChunk = { type: "text-delta"; textDelta: string };
export interface CitationSource {
  id?: string;
  citation_id?: string;
  title: string;
  url?: string;
  sourceType?: string;
  source_type?: string;
  sourceId?: string;
  source_id?: string;
  chunkId?: string;
  chunk_id?: string;
  chunkIndex?: number;
  chunk_index?: number;
  score?: number;
  curriculum?: string | null;
  subject?: string | null;
  level?: string | null;
  resourceType?: string | null;
  sourceClass?: string | null;
  academicYear?: number | null;
  jurisdiction?: string | null;
  awardingBody?: string | null;
  qualification?: string | null;
  pathway?: string | null;
  assessmentType?: string | null;
  learningOutcome?: string | null;
  syllabusEdition?: string | null;
  effectiveDate?: string | null;
  language?: string | null;
  pageNumbers?: number[];
  page_numbers?: number[];
  source_url?: string;
  source_attribution?: string | null;
  license_name?: string | null;
  license_url?: string | null;
  resource_type?: string | null;
  source_class?: string | null;
  academic_year?: number | null;
  attribution?: string | null;
  license?: string | null;
  licenseUrl?: string | null;
}

export interface CitationAudit {
  available_ids: string[];
  cited_ids: string[];
  unknown_ids: string[];
  uncited_ids: string[];
  has_unknown_ids: boolean;
}

export type SseAnnotationChunk = {
  type: "message-annotations";
  annotations: {
    messageId?: string;
    threadTitle?: string;
    sources?: CitationSource[];
    citationAudit?: CitationAudit;
  }[];
};
export type SseStepStartChunk = { type: "step-start"; step: number };
export type SseStepFinishChunk = { type: "step-finish"; step: number; finishReason?: string };
export type SseToolCallChunk = { type: "tool-call"; toolCallId: string; toolName: string };
export type SseToolResultChunk = {
  type: "tool-result";
  toolCallId: string;
  toolName: string;
  ok?: boolean;
};
export type SseToolStatusChunk = {
  type: "tool-status";
  toolName: string;
  status: string;
  message: string;
};
export type SseActivityChunk = {
  type: "activity";
  activityId: string;
  label: string;
  status: "waiting" | "active" | "completed" | "error";
};
export interface BillingEstimate {
  estimatedCredits: number;
  includedCredits: number;
  purchasedCredits: number;
  maxOperationCredits: number | null;
}
export type SseBillingEstimateChunk = BillingEstimate & { type: "billing-estimate" };
export type SseErrorChunk = { type: "error"; error: string };
export type SseChunk =
  | SseDeltaChunk
  | SseAnnotationChunk
  | SseStepStartChunk
  | SseStepFinishChunk
  | SseToolCallChunk
  | SseToolResultChunk
  | SseToolStatusChunk
  | SseActivityChunk
  | SseBillingEstimateChunk
  | SseErrorChunk;

export interface StreamCallbacks {
  onChunk: (text: string) => void;
  onMessageId?: (id: string) => void;
  onThreadTitle?: (title: string) => void;
  onSources?: (sources: CitationSource[]) => void;
  onCitationAudit?: (audit: CitationAudit) => void;
  onStepStart?: (step: number) => void;
  onToolCall?: (call: { toolCallId: string; toolName: string }) => void;
  onToolResult?: (result: { toolCallId: string; toolName: string; ok?: boolean }) => void;
  onToolStatus?: (status: { toolName: string; status: string; message: string }) => void;
  onActivity?: (activity: {
    activityId: string;
    label: string;
    status: "waiting" | "active" | "completed" | "error";
  }) => void;
  onBillingEstimate?: (estimate: BillingEstimate) => void;
  onStepFinish?: (step: number, finishReason?: string) => void;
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
  onRateLimit?: (action: RateLimitAction) => void;
  onUnauthorized?: () => void;
}

// ─── GilaniApiClient ─────────────────────────────────────────────────────────

export class GilaniApiClient {
  [x: string]: unknown;
  private readonly baseUrl: string;
  private readonly getAccessToken: () => Promise<string | null> | string | null;
  private readonly onRateLimit?: (action: RateLimitAction) => void;
  private readonly onUnauthorized?: () => void;

  constructor(options: ApiClientOptions) {
    this.baseUrl = resolveBaseUrl(options.baseUrl);
    this.getAccessToken = options.getAccessToken;
    this.onRateLimit = options.onRateLimit;
    this.onUnauthorized = options.onUnauthorized;
  }

  private async authHeaders(): Promise<Headers> {
    const token = await this.getAccessToken();
    const headers = new Headers({ Accept: "application/json" });
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return headers;
  }

  private async upload<T>(
    path: string,
    formData: FormData,
    onProgress?: (progress: number) => void,
    rateLimitAction?: RateLimitAction,
  ): Promise<T> {
    const headers = await this.authHeaders();
    return new Promise<T>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `${this.baseUrl}${path}`);
      xhr.timeout = 120_000;
      const authorization = headers.get("Authorization");
      if (authorization) xhr.setRequestHeader("Authorization", authorization);
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) {
          onProgress?.(Math.min(100, Math.round((event.loaded / event.total) * 100)));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          try {
            resolve((xhr.responseText ? JSON.parse(xhr.responseText) : undefined) as T);
          } catch {
            reject(
              new ApiClientError(xhr.status, {
                code: "INVALID_RESPONSE",
                message: "Invalid server response.",
              }),
            );
          }
          return;
        }
        if (xhr.status === 401 && headers.has("Authorization")) {
          this.onUnauthorized?.();
        }
        if (xhr.status === 429 && rateLimitAction) this.onRateLimit?.(rateLimitAction);
        let detail: ApiErrorDetail = {
          code: "HTTP_ERROR",
          message: "The upload could not be completed.",
        };
        try {
          const body = JSON.parse(xhr.responseText) as { error?: ApiErrorDetail };
          if (body.error) detail = body.error;
        } catch {
          // Keep the safe fallback and never show raw proxy diagnostics.
        }
        reject(new ApiClientError(xhr.status, detail));
      };
      xhr.onerror = () =>
        reject(
          new ApiClientError(0, { code: "NETWORK_ERROR", message: "Upload connection failed." }),
        );
      xhr.ontimeout = () =>
        reject(new ApiClientError(408, { code: "TIMEOUT", message: "Upload timed out." }));
      xhr.send(formData);
    });
  }

  private inFlightGets = new Map<string, Promise<unknown>>();

  private async request<T>(
    path: string,
    init: RequestInit = {},
    rateLimitAction?: RateLimitAction,
  ): Promise<T> {
    const method = (init.method || "GET").toUpperCase();
    if (method === "GET" && !init.signal) {
      const existing = this.inFlightGets.get(path);
      if (existing) return existing as Promise<T>;
      const pending = this.executeRequest<T>(path, init, rateLimitAction).finally(() => {
        this.inFlightGets.delete(path);
      });
      this.inFlightGets.set(path, pending);
      return pending;
    }
    return this.executeRequest<T>(path, init, rateLimitAction);
  }

  private async executeRequest<T>(
    path: string,
    init: RequestInit = {},
    rateLimitAction?: RateLimitAction,
  ): Promise<T> {
    const headers = await this.authHeaders();
    if (init.body !== undefined && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      if (response.status === 401 && headers.has("Authorization")) {
        this.onUnauthorized?.();
      }
      if (response.status === 429 && rateLimitAction) this.onRateLimit?.(rateLimitAction);
      let detail: ApiErrorDetail = {
        code: "HTTP_ERROR",
        message: `Request failed with status ${response.status}`,
      };
      try {
        const body = (await response.json()) as {
          error?: ApiErrorDetail;
          detail?: string | { message?: string };
        };
        if (body?.error) {
          detail = body.error;
        } else if (typeof body?.detail === "string") {
          detail = { code: "HTTP_ERROR", message: body.detail };
        } else if (body?.detail?.message) {
          detail = { code: "HTTP_ERROR", message: body.detail.message };
        }
      } catch {
        // Non-JSON error response; keep fallback.
      }
      throw new ApiClientError(response.status, detail);
    }
    if (response.status === 204 || response.headers.get("content-length") === "0") {
      return undefined as T;
    }
    const text = await response.text();
    if (!text) return undefined as T;
    return JSON.parse(text) as T;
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

  listThreads(params?: { limit?: number; offset?: number }): Promise<ThreadListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<ThreadListResponse>(`${API_ENDPOINTS.threads.list}${suffix}`, {
      method: "GET",
    });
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

  deleteThread(threadId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.threads.delete(threadId), { method: "DELETE" });
  }

  // ── Messages ──────────────────────────────────────────────────────────────

  listMessages(
    threadId: string,
    params?: { limit?: number; offset?: number },
  ): Promise<MessageListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<MessageListResponse>(
      `${API_ENDPOINTS.threads.messages(threadId)}${suffix}`,
      {
        method: "GET",
      },
    );
  }

  editMessage(
    threadId: string,
    messageId: string,
    payload: EditMessageRequest,
  ): Promise<EditMessageResponse> {
    return this.request<EditMessageResponse>(
      API_ENDPOINTS.threads.editMessage(threadId, messageId),
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      },
    );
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

  renewChatAttachmentUrl(fileId: string): Promise<{ url: string; expires_in_seconds: number }> {
    return this.request<{ url: string; expires_in_seconds: number }>(
      `/v1/chat/attachments/${encodeURIComponent(fileId)}/url`,
      { method: "GET" },
    );
  }

  async uploadChatAttachment(
    file: File,
    onProgress?: (progress: number) => void,
  ): Promise<ChatAttachmentUploadResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return this.upload<ChatAttachmentUploadResponse>(
      API_ENDPOINTS.chat.uploadAttachment,
      formData,
      onProgress,
    );
  }

  // ── Notes ─────────────────────────────────────────────────────────────────

  async uploadNote(
    file: File,
    title?: string,
    onProgress?: (progress: number) => void,
  ): Promise<NoteUploadResponse> {
    // Do not set Content-Type header so the browser sets the multipart boundary automatically
    const formData = new FormData();
    formData.append("file", file);
    if (title) formData.append("title", title);

    return this.upload<NoteUploadResponse>(
      API_ENDPOINTS.notes.upload,
      formData,
      onProgress,
      "notes",
    );
  }

  listNotes(params?: {
    limit?: number;
    offset?: number;
    search?: string;
    status?: string;
  }): Promise<NoteListResponse> {
    const query = new URLSearchParams();
    if (params?.limit !== undefined) query.set("limit", String(params.limit));
    if (params?.offset !== undefined) query.set("offset", String(params.offset));
    if (params?.search?.trim()) query.set("search", params.search.trim());
    if (params?.status) query.set("status", params.status);
    const qs = query.toString();
    const path = qs ? `${API_ENDPOINTS.notes.list}?${qs}` : API_ENDPOINTS.notes.list;
    return this.request<NoteListResponse>(path, { method: "GET" });
  }

  getNote(noteId: string): Promise<NoteResponse> {
    return this.request<NoteResponse>(API_ENDPOINTS.notes.get(noteId), { method: "GET" });
  }

  deleteNote(noteId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.notes.delete(noteId), { method: "DELETE" });
  }

  retryNote(noteId: string): Promise<NoteResponse> {
    return this.request<NoteResponse>(
      API_ENDPOINTS.notes.retry(noteId),
      { method: "POST" },
      "notes",
    );
  }

  // ── Auth ──────────────────────────────────────────────────────────────────

  sendOtp(destination: string, channel: "email" | "sms"): Promise<{ message?: string }> {
    return this.request<{ message?: string }>(API_ENDPOINTS.auth.sendOtp, {
      method: "POST",
      body: JSON.stringify({ channel, destination }),
    });
  }

  verifyOtp(
    destination: string,
    token: string,
    channel: "email" | "sms",
  ): Promise<{ access_token: string; token_type?: string; is_new_user: boolean }> {
    return this.request<{ access_token: string; token_type?: string; is_new_user: boolean }>(
      API_ENDPOINTS.auth.verifyOtp,
      {
        method: "POST",
        body: JSON.stringify({ channel, destination, token }),
      },
    );
  }

  completeProfile(payload: CompleteProfileRequest): Promise<MeResponse> {
    return this.request<MeResponse>(API_ENDPOINTS.auth.completeProfile, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  requestGuardianConsent(guardianEmail: string): Promise<{ status: string; message: string }> {
    return this.request(API_ENDPOINTS.auth.guardianConsentRequest, {
      method: "POST",
      body: JSON.stringify({ guardian_email: guardianEmail }),
    });
  }

  async confirmGuardianConsent(payload: {
    token: string;
    guardian_name: string;
    relationship: "parent" | "legal_guardian";
    accepted: boolean;
  }): Promise<{ status: string; message: string }> {
    const response = await fetch(`${this.baseUrl}${API_ENDPOINTS.auth.guardianConsentConfirm}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify(payload),
    });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = body?.error as ApiErrorDetail | undefined;
      throw new ApiClientError(
        response.status,
        detail ?? {
          code: "CONSENT_ERROR",
          message: "The consent decision could not be recorded.",
        },
      );
    }
    return body as { status: string; message: string };
  }

  getGoogleOAuthUrl(
    redirectTo?: string,
  ): Promise<{ url: string; provider: string; code_verifier: string }> {
    const qs = redirectTo ? `?redirect_to=${encodeURIComponent(redirectTo)}` : "";
    return this.request<{ url: string; provider: string; code_verifier: string }>(
      `${API_ENDPOINTS.auth.googleOAuth}${qs}`,
      { method: "GET" },
    );
  }

  exchangeGoogleOAuthCode(
    code: string,
    codeVerifier: string,
  ): Promise<{ access_token: string; refresh_token: string; is_new_user: boolean }> {
    return this.request<{ access_token: string; refresh_token: string; is_new_user: boolean }>(
      API_ENDPOINTS.auth.googleExchange,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code, code_verifier: codeVerifier }),
      },
    );
  }

  // ── Quizzes ───────────────────────────────────────────────────────────────

  getQuizOptions(): Promise<QuizFormOptionsResponse> {
    return this.request<QuizFormOptionsResponse>(API_ENDPOINTS.quizzes.options, { method: "GET" });
  }

  listQuizzes(limit = 50, offset = 0): Promise<QuizListResponse> {
    return this.request<QuizListResponse>(
      `${API_ENDPOINTS.quizzes.list}?limit=${limit}&offset=${offset}`,
      { method: "GET" },
    );
  }

  getQuizProgress(): Promise<QuizProgressResponse> {
    return this.request<QuizProgressResponse>(API_ENDPOINTS.quizzes.progress, { method: "GET" });
  }

  generateQuiz(payload: {
    topic: string;
    difficulty?: string;
    question_count?: number;
  }): Promise<QuizResponse> {
    return this.request<QuizResponse>(
      API_ENDPOINTS.quizzes.generate,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      "quizzes",
    );
  }

  getQuiz(quizId: string): Promise<QuizResponse> {
    return this.request<QuizResponse>(API_ENDPOINTS.quizzes.get(quizId), { method: "GET" });
  }

  checkQuizAnswer(
    quizId: string,
    payload: { attempt_id: string; question_id: string; selected_index: number },
  ): Promise<QuizAnswerFeedback> {
    return this.request<QuizAnswerFeedback>(API_ENDPOINTS.quizzes.checkAnswer(quizId), {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  submitQuizAttempt(
    quizId: string,
    payload: {
      attempt_id: string;
      answers: { question_id: string; selected_index: number; topic?: string }[];
    },
  ): Promise<QuizAttemptResponse> {
    return this.request<QuizAttemptResponse>(API_ENDPOINTS.quizzes.submitAttempt(quizId), {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  deleteQuiz(quizId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.quizzes.delete(quizId), { method: "DELETE" });
  }

  getRevisionSchedule(): Promise<RevisionScheduleResponse> {
    return this.request<RevisionScheduleResponse>(API_ENDPOINTS.revision.schedule, {
      method: "GET",
    });
  }

  // ── Study Plans ───────────────────────────────────────────────────────────

  listStudyPlans(limit = 50, offset = 0): Promise<StudyPlanListResponse> {
    return this.request<StudyPlanListResponse>(
      `${API_ENDPOINTS.studyPlans.list}?limit=${limit}&offset=${offset}`,
      { method: "GET" },
    );
  }

  generateStudyPlan(payload: {
    goal: string;
    exam_date?: string | null;
    subjects?: string[];
    daily_hours?: number;
  }): Promise<StudyPlanResponse> {
    return this.request<StudyPlanResponse>(
      API_ENDPOINTS.studyPlans.generate,
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
      "planners",
    );
  }

  getStudyPlan(planId: string): Promise<StudyPlanResponse> {
    return this.request<StudyPlanResponse>(API_ENDPOINTS.studyPlans.get(planId), { method: "GET" });
  }

  toggleStudyPlanItem(itemId: string, completed?: boolean): Promise<StudyPlanItem> {
    return this.request<StudyPlanItem>(API_ENDPOINTS.studyPlans.toggleItem(itemId), {
      method: "PATCH",
      body: completed !== undefined ? JSON.stringify({ completed }) : JSON.stringify({}),
    });
  }

  deleteStudyPlan(planId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.studyPlans.delete(planId), { method: "DELETE" });
  }

  // ── Notifications ─────────────────────────────────────────────────────────

  listNotifications(limit = 30): Promise<NotificationListResponse> {
    return this.request<NotificationListResponse>(
      `${API_ENDPOINTS.notifications.list}?limit=${limit}`,
      { method: "GET" },
    );
  }

  getPushPublicKey(): Promise<{ public_key: string }> {
    return this.request<{ public_key: string }>(API_ENDPOINTS.notifications.pushPublicKey, {
      method: "GET",
    });
  }

  subscribePush(subscription: PushSubscriptionPayload): Promise<{ ok: boolean }> {
    return this.request<{ ok: boolean }>(API_ENDPOINTS.notifications.pushSubscribe, {
      method: "POST",
      body: JSON.stringify({ subscription }),
    });
  }

  unsubscribePush(): Promise<{ ok: boolean }> {
    return this.request<{ ok: boolean }>(API_ENDPOINTS.notifications.pushUnsubscribe, {
      method: "DELETE",
    });
  }

  markNotificationsRead(notificationIds?: string[]): Promise<{ marked_count: number }> {
    return this.request<{ marked_count: number }>(API_ENDPOINTS.notifications.markRead, {
      method: "PATCH",
      body: JSON.stringify(notificationIds ? { notification_ids: notificationIds } : {}),
    });
  }

  deleteNotification(notificationId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.notifications.delete(notificationId), {
      method: "DELETE",
    });
  }

  clearAllNotifications(): Promise<{ deleted_count?: number }> {
    return this.request<{ deleted_count?: number }>(API_ENDPOINTS.notifications.clearAll, {
      method: "DELETE",
    });
  }

  // ── Payments, Wallet & Rate Limits ────────────────────────────────────────

  getAIUsageHistory(limit = 50, offset = 0): Promise<AIUsageHistoryItem[]> {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    return this.request<AIUsageHistoryItem[]>(`${API_ENDPOINTS.payments.aiUsage}?${params}`, {
      method: "GET",
    });
  }

  getWallet(): Promise<WalletBalanceResponse> {
    return this.request<WalletBalanceResponse>(API_ENDPOINTS.payments.wallet, { method: "GET" });
  }

  listPlans(): Promise<PlanDetailsResponse[]> {
    return this.request<PlanDetailsResponse[]>(API_ENDPOINTS.payments.plans, { method: "GET" });
  }

  initiateMpesaPayment(payload: {
    phone: string;
    plan: "pro" | "topup";
    amount?: number;
    idempotency_key: string;
  }): Promise<MpesaInitiateResponse> {
    return this.request<MpesaInitiateResponse>(API_ENDPOINTS.payments.mpesaInitiate, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  getPaymentStatus(paymentId: string): Promise<PaymentStatusResponse> {
    return this.request<PaymentStatusResponse>(API_ENDPOINTS.payments.status(paymentId), {
      method: "GET",
    });
  }

  getRateLimitStatus(): Promise<RateLimitStatusResponse> {
    return this.request<RateLimitStatusResponse>(API_ENDPOINTS.rateLimits.status, {
      method: "GET",
    });
  }

  // ── Settings ──────────────────────────────────────────────────────────────

  getSettings(): Promise<SettingsResponse> {
    return this.request<SettingsResponse>(API_ENDPOINTS.settings.get, { method: "GET" });
  }

  updateSettings(payload: SettingsUpdateRequest): Promise<SettingsResponse> {
    return this.request<SettingsResponse>(API_ENDPOINTS.settings.update, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  exportData(): Promise<unknown> {
    return this.request<unknown>(API_ENDPOINTS.settings.export, { method: "GET" });
  }

  private async downloadBlob(path: string, accept: string): Promise<Blob> {
    const headers = await this.authHeaders();
    headers.set("Accept", accept);
    const response = await fetch(`${this.baseUrl}${path}`, {
      method: "GET",
      headers,
    });
    if (!response.ok) {
      if (response.status === 401 && headers.has("Authorization")) {
        this.onUnauthorized?.();
      }
      let detail: ApiErrorDetail = {
        code: "HTTP_ERROR",
        message: `Request failed with status ${response.status}`,
      };
      try {
        const body = (await response.json()) as {
          error?: ApiErrorDetail;
          detail?: string | { message?: string };
        };
        if (body?.error) {
          detail = body.error;
        } else if (typeof body?.detail === "string") {
          detail = { code: "HTTP_ERROR", message: body.detail };
        } else if (body?.detail?.message) {
          detail = { code: "HTTP_ERROR", message: body.detail.message };
        }
      } catch {
        // Keep the fallback for non-JSON error responses.
      }
      throw new ApiClientError(response.status, detail);
    }
    return response.blob();
  }

  exportDataArchive(): Promise<Blob> {
    return this.downloadBlob(API_ENDPOINTS.settings.exportArchive, "application/zip");
  }

  downloadPaymentInvoice(paymentId: string): Promise<Blob> {
    return this.downloadBlob(API_ENDPOINTS.payments.invoice(paymentId), "application/pdf");
  }

  requestAccountDeletion(): Promise<unknown> {
    return this.request<unknown>(API_ENDPOINTS.settings.requestDeletion, { method: "POST" });
  }

  confirmAccountDeletion(otp: string): Promise<unknown> {
    return this.request<unknown>(API_ENDPOINTS.settings.confirmDeletion, {
      method: "POST",
      body: JSON.stringify({ otp }),
    });
  }

  // ── Teacher ───────────────────────────────────────────────────────────────

  async lookupTeacher(email: string): Promise<TeacherLookupResponse> {
    try {
      return await this.request<TeacherLookupResponse>(API_ENDPOINTS.teacher.lookup(email), {
        method: "GET",
      });
    } catch (error) {
      if (error instanceof ApiClientError && error.status === 404) {
        throw new ApiClientError(404, {
          code: "TEACHER_NOT_FOUND",
          message: "No active, verified teacher was found for that email.",
        });
      }
      throw error;
    }
  }

  listTeacherEscalations(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<TeacherEscalationItem[]> {
    return this.request<TeacherEscalationItem[]>(API_ENDPOINTS.teacher.escalations(params), {
      method: "GET",
    });
  }

  reviewTeacherEscalation(
    id: string,
    payload: { resolution_note?: string; status: "in_review" | "resolved" | "closed" },
  ): Promise<TeacherEscalationItem> {
    return this.request<TeacherEscalationItem>(API_ENDPOINTS.teacher.reviewEscalation(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  getTeacherEscalationMessages(
    id: string,
    params?: { limit?: number; offset?: number },
  ): Promise<MessageListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<MessageListResponse>(
      `${API_ENDPOINTS.teacher.escalationMessages(id)}${suffix}`,
      { method: "GET" },
    );
  }

  listTeacherAssignments(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<TeacherAssignmentListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<TeacherAssignmentListResponse>(
      `${API_ENDPOINTS.teacher.assignments}${suffix}`,
      { method: "GET" },
    );
  }

  listTeacherLearners(params?: {
    limit?: number;
    offset?: number;
  }): Promise<TeacherAssignmentListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<TeacherAssignmentListResponse>(
      `${API_ENDPOINTS.teacher.learners}${suffix}`,
      { method: "GET" },
    );
  }

  getTeacherLearnerProgress(studentId: string): Promise<TeacherLearnerProgressResponse> {
    return this.request<TeacherLearnerProgressResponse>(
      API_ENDPOINTS.teacher.learnerProgress(studentId),
      { method: "GET" },
    );
  }

  createTeacherAssignment(payload: TeacherAssignmentCreatePayload): Promise<TeacherAssignmentItem> {
    return this.request<TeacherAssignmentItem>(API_ENDPOINTS.teacher.assignments, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  listTeacherSchoolRoster(params?: {
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<TeacherSchoolRosterResponse> {
    return this.request<TeacherSchoolRosterResponse>(API_ENDPOINTS.teacher.schoolRoster(params), {
      method: "GET",
    });
  }

  revokeTeacherAssignment(id: string): Promise<TeacherAssignmentItem> {
    return this.request<TeacherAssignmentItem>(API_ENDPOINTS.teacher.revokeAssignment(id), {
      method: "POST",
    });
  }

  listStudentTeacherAssignments(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<TeacherAssignmentListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<TeacherAssignmentListResponse>(
      `${API_ENDPOINTS.student.teacherAssignments}${suffix}`,
      { method: "GET" },
    );
  }

  respondToTeacherAssignment(
    id: string,
    payload: TeacherAssignmentRespondPayload,
  ): Promise<TeacherAssignmentItem> {
    return this.request<TeacherAssignmentItem>(API_ENDPOINTS.student.teacherAssignment(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  endTeacherAssignment(id: string): Promise<TeacherAssignmentItem> {
    return this.request<TeacherAssignmentItem>(API_ENDPOINTS.student.endTeacherAssignment(id), {
      method: "POST",
    });
  }

  listVerifiedSchools(params?: {
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<VerifiedSchoolListResponse> {
    return this.request<VerifiedSchoolListResponse>(API_ENDPOINTS.student.schools(params), {
      method: "GET",
    });
  }

  listStudentSchoolMemberships(): Promise<{ items: StudentSchoolMembership[] }> {
    return this.request<{ items: StudentSchoolMembership[] }>(
      API_ENDPOINTS.student.schoolMemberships,
      { method: "GET" },
    );
  }

  requestStudentSchoolMembership(schoolId: string): Promise<StudentSchoolMembership> {
    return this.request<StudentSchoolMembership>(API_ENDPOINTS.student.schoolMemberships, {
      method: "POST",
      body: JSON.stringify({ school_id: schoolId }),
    });
  }

  withdrawStudentSchoolMembership(id: string): Promise<StudentSchoolMembership> {
    return this.request<StudentSchoolMembership>(
      API_ENDPOINTS.student.withdrawSchoolMembership(id),
      {
        method: "POST",
      },
    );
  }

  getTeacherApplicationStatus(): Promise<TeacherApplicationStatusResponse> {
    return this.request<TeacherApplicationStatusResponse>(API_ENDPOINTS.teacher.application, {
      method: "GET",
    });
  }

  listTeacherSchools(search?: string): Promise<TeacherSchoolListResponse> {
    return this.request<TeacherSchoolListResponse>(API_ENDPOINTS.teacher.schools(search), {
      method: "GET",
    });
  }

  submitTeacherApplication(payload: TeacherApplicationPayload): Promise<TeacherApplication> {
    return this.request<TeacherApplication>(API_ENDPOINTS.teacher.applications, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateTeacherApplication(
    id: string,
    payload: TeacherApplicationUpdatePayload,
  ): Promise<TeacherApplication> {
    return this.request<TeacherApplication>(API_ENDPOINTS.teacher.updateApplication(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  withdrawTeacherApplication(id: string): Promise<TeacherApplication> {
    return this.request<TeacherApplication>(API_ENDPOINTS.teacher.withdrawApplication(id), {
      method: "POST",
    });
  }

  listAdminTeacherApplications(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminTeacherApplicationListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminTeacherApplicationListResponse>(
      `${API_ENDPOINTS.admin.teacherApplications}${suffix}`,
      { method: "GET" },
    );
  }

  reviewAdminTeacherApplication(
    id: string,
    payload: AdminTeacherApplicationReviewPayload,
  ): Promise<AdminTeacherApplication> {
    return this.request<AdminTeacherApplication>(API_ENDPOINTS.admin.teacherApplication(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  listAdminTeacherSchools(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminSchoolListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminSchoolListResponse>(`${API_ENDPOINTS.admin.schools}${suffix}`, {
      method: "GET",
    });
  }

  reviewAdminTeacherSchool(id: string, payload: AdminSchoolReviewPayload): Promise<AdminSchool> {
    return this.request<AdminSchool>(API_ENDPOINTS.admin.school(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  listAdminStudentSchoolMemberships(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminStudentSchoolMembershipListResponse> {
    return this.request<AdminStudentSchoolMembershipListResponse>(
      API_ENDPOINTS.admin.schoolMemberships(params),
      { method: "GET" },
    );
  }

  reviewAdminStudentSchoolMembership(
    id: string,
    payload: AdminStudentSchoolMembershipReviewPayload,
  ): Promise<AdminStudentSchoolMembership> {
    return this.request<AdminStudentSchoolMembership>(API_ENDPOINTS.admin.schoolMembership(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  // ── Learning Resources ───────────────────────────────────────────────────

  listResources(params?: {
    curriculum?: string;
    subject?: string;
    topic?: string;
    module?: string;
    level?: string;
    resource_type?: string;
    academic_year?: number;
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<LearningResourceList> {
    const query = new URLSearchParams();
    Object.entries(params ?? {}).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(key, String(value));
    });
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<LearningResourceList>(`${API_ENDPOINTS.resources.list}${suffix}`, {
      method: "GET",
    });
  }

  listRestrictedResources(params?: {
    curriculum?: string;
    subject?: string;
    topic?: string;
    module?: string;
    level?: string;
    resource_type?: string;
    academic_year?: number;
    search?: string;
    limit?: number;
    offset?: number;
  }): Promise<LearningResourceList> {
    const query = new URLSearchParams();
    Object.entries(params ?? {}).forEach(([key, value]) => {
      if (value !== undefined && value !== "") query.set(key, String(value));
    });
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<LearningResourceList>(`${API_ENDPOINTS.resources.restricted}${suffix}`, {
      method: "GET",
    });
  }

  getResourceDownloadUrl(resourceId: string): Promise<{
    download_url: string;
    expires_in_seconds: number;
  }> {
    return this.request(API_ENDPOINTS.resources.download(resourceId), { method: "GET" });
  }

  listAdminResources(params?: { limit?: number; offset?: number }): Promise<LearningResourceList> {
    const query = new URLSearchParams();
    if (params?.limit !== undefined) query.set("limit", String(params.limit));
    if (params?.offset !== undefined) query.set("offset", String(params.offset));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return this.request<LearningResourceList>(`${API_ENDPOINTS.admin.resources}${suffix}`, {
      method: "GET",
    });
  }

  async uploadAdminResource(payload: ResourceUploadPayload): Promise<{
    id: string;
    title: string;
    publication_status: string;
    message: string;
  }> {
    const headers = await this.authHeaders();
    const formData = new FormData();
    Object.entries(payload).forEach(([key, value]) => {
      if (value !== undefined && value !== null) {
        formData.append(
          key,
          value instanceof File
            ? value
            : key === "source_metadata"
              ? JSON.stringify(value)
              : String(value),
        );
      }
    });
    const response = await fetch(`${this.baseUrl}${API_ENDPOINTS.admin.resources}`, {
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
        // Keep fallback error.
      }
      throw new ApiClientError(response.status, detail);
    }
    return (await response.json()) as {
      id: string;
      title: string;
      publication_status: string;
      message: string;
    };
  }

  updateAdminResource(
    resourceId: string,
    payload: ResourceUpdatePayload,
  ): Promise<LearningResource> {
    return this.request<LearningResource>(API_ENDPOINTS.admin.resource(resourceId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  archiveAdminResource(resourceId: string): Promise<void> {
    return this.request<void>(API_ENDPOINTS.admin.resource(resourceId), { method: "DELETE" });
  }

  // ── Admin ─────────────────────────────────────────────────────────────────

  // ── AI Billing Administration ────────────────────────────────────────────

  listAIModels(): Promise<AIModelItem[]> {
    return this.request<AIModelItem[]>(API_ENDPOINTS.admin.aiBilling.models, { method: "GET" });
  }

  createAIModel(payload: Omit<AIModelItem, "id">): Promise<AIModelItem> {
    return this.request<AIModelItem>(API_ENDPOINTS.admin.aiBilling.models, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  updateAIModel(id: string, payload: Partial<Omit<AIModelItem, "id">>): Promise<AIModelItem> {
    return this.request<AIModelItem>(API_ENDPOINTS.admin.aiBilling.model(id), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  listAIModelPrices(modelId: string): Promise<AIModelPriceItem[]> {
    return this.request<AIModelPriceItem[]>(API_ENDPOINTS.admin.aiBilling.modelPrices(modelId), {
      method: "GET",
    });
  }

  createAIModelPrice(
    modelId: string,
    payload: Omit<AIModelPriceItem, "id" | "model_id" | "version" | "effective_to">,
  ): Promise<AIModelPriceItem> {
    return this.request<AIModelPriceItem>(API_ENDPOINTS.admin.aiBilling.modelPrices(modelId), {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  async listAIRoutingPolicies(): Promise<AIRoutingPolicyItem[]> {
    const response = await this.request<{ items: AIRoutingPolicyItem[]; total: number }>(
      API_ENDPOINTS.admin.aiBilling.routingPolicies,
      { method: "GET" },
    );
    return response.items;
  }

  upsertAIRoutingPolicy(payload: AIRoutingPolicyPayload): Promise<AIRoutingPolicyItem> {
    return this.request<AIRoutingPolicyItem>(API_ENDPOINTS.admin.aiBilling.routingPolicies, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  listAIPlanEntitlements(): Promise<AIPlanEntitlement[]> {
    return this.request<AIPlanEntitlement[]>(API_ENDPOINTS.admin.aiBilling.plans, {
      method: "GET",
    });
  }

  updateAIPlanEntitlement(
    planKey: string,
    payload: Omit<AIPlanEntitlement, "plan_key">,
  ): Promise<AIPlanEntitlement> {
    return this.request<AIPlanEntitlement>(API_ENDPOINTS.admin.aiBilling.plan(planKey), {
      method: "PUT",
      body: JSON.stringify(payload),
    });
  }

  getAIUsageReport(params?: { startAt?: string; endAt?: string }): Promise<AIUsageReportRow[]> {
    const query = new URLSearchParams();
    if (params?.startAt) query.set("start_at", params.startAt);
    if (params?.endAt) query.set("end_at", params.endAt);
    const suffix = query.toString();
    return this.request<AIUsageReportRow[]>(
      `${API_ENDPOINTS.admin.aiBilling.usage}${suffix ? `?${suffix}` : ""}`,
      { method: "GET" },
    );
  }

  listAIProviderSpendLimits(): Promise<AIProviderSpendLimit[]> {
    return this.request<AIProviderSpendLimit[]>(API_ENDPOINTS.admin.aiBilling.providerSpendLimits, {
      method: "GET",
    });
  }

  updateAIProviderSpendLimit(
    providerKey: string,
    payload: AIProviderSpendLimitPayload,
  ): Promise<AIProviderSpendLimit> {
    const routeKey = providerKey === "*" ? "global" : providerKey;
    return this.request<AIProviderSpendLimit>(
      API_ENDPOINTS.admin.aiBilling.providerSpendLimit(routeKey),
      { method: "PUT", body: JSON.stringify(payload) },
    );
  }

  importAIProviderInvoice(payload: AIProviderInvoiceImportPayload): Promise<AIProviderInvoice> {
    return this.request<AIProviderInvoice>(API_ENDPOINTS.admin.aiBilling.providerInvoices, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  listAIProviderInvoices(): Promise<AIProviderInvoice[]> {
    return this.request<AIProviderInvoice[]>(API_ENDPOINTS.admin.aiBilling.providerInvoices, {
      method: "GET",
    });
  }

  reconcileAIProviderInvoice(id: string): Promise<AIProviderInvoiceReconciliation> {
    return this.request<AIProviderInvoiceReconciliation>(
      API_ENDPOINTS.admin.aiBilling.providerInvoiceReconciliation(id),
      { method: "GET" },
    );
  }

  listAIReservationsForReview(limit = 50): Promise<AIReservationReviewItem[]> {
    const params = new URLSearchParams({ limit: String(limit) });
    return this.request<AIReservationReviewItem[]>(
      `${API_ENDPOINTS.admin.aiBilling.reservationsForReview}?${params}`,
      { method: "GET" },
    );
  }

  releaseUnusedAIReservation(
    id: string,
    payload: { reason: string },
  ): Promise<AIReservationReviewItem> {
    return this.request<AIReservationReviewItem>(
      API_ENDPOINTS.admin.aiBilling.releaseUnusedReservation(id),
      { method: "POST", body: JSON.stringify(payload) },
    );
  }

  resolveReviewedAIReservation(
    id: string,
    payload: { reason: string },
  ): Promise<AIReservationReviewItem> {
    return this.request<AIReservationReviewItem>(
      API_ENDPOINTS.admin.aiBilling.resolveReviewedReservation(id),
      { method: "POST", body: JSON.stringify(payload) },
    );
  }

  writeOffAIReservation(id: string, payload: { reason: string }): Promise<AIReservationReviewItem> {
    return this.request<AIReservationReviewItem>(
      API_ENDPOINTS.admin.aiBilling.writeOffReservation(id),
      { method: "POST", body: JSON.stringify(payload) },
    );
  }

  listAdminUsers(params?: {
    limit?: number;
    offset?: number;
    search?: string;
    role?: "student" | "teacher" | "admin";
  }): Promise<AdminUserListResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    if (params?.search?.trim()) qs.set("search", params.search.trim());
    if (params?.role) qs.set("role", params.role);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminUserListResponse>(`${API_ENDPOINTS.admin.users}${suffix}`, {
      method: "GET",
    });
  }

  updateAdminUserStatus(
    userId: string,
    payload: UpdateUserStatusRequest,
  ): Promise<UpdateUserStatusResponse> {
    return this.request<UpdateUserStatusResponse>(API_ENDPOINTS.admin.updateStatus(userId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  getAdminActivityReport(days = 30): Promise<AdminPlatformReportResponse> {
    const params = new URLSearchParams({ days: String(days) });
    return this.request<AdminPlatformReportResponse>(
      `${API_ENDPOINTS.admin.activityReport}?${params.toString()}`,
      { method: "GET" },
    );
  }

  getAdminNotificationHealth(): Promise<AdminNotificationHealthResponse> {
    return this.request<AdminNotificationHealthResponse>(API_ENDPOINTS.admin.notificationHealth, {
      method: "GET",
    });
  }

  listAdminAuditLogs(params?: {
    action?: string;
    actor_id?: string;
    subject_id?: string;
    start_at?: string;
    end_at?: string;
    limit?: number;
    offset?: number;
  }): Promise<AdminAuditLogListResponse> {
    const qs = new URLSearchParams();
    if (params?.action) qs.set("action", params.action);
    if (params?.actor_id) qs.set("actor_id", params.actor_id);
    if (params?.subject_id) qs.set("subject_id", params.subject_id);
    if (params?.start_at) qs.set("start_at", params.start_at);
    if (params?.end_at) qs.set("end_at", params.end_at);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminAuditLogListResponse>(`${API_ENDPOINTS.admin.auditLogs}${suffix}`, {
      method: "GET",
    });
  }

  requestAdminAssistedDeletion(
    userId: string,
    reason: string,
  ): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>(
      API_ENDPOINTS.admin.requestAccountDeletion(userId),
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      },
    );
  }

  getAdminAccountDeletionStatus(userId: string): Promise<AdminAccountDeletionStatus> {
    return this.request<AdminAccountDeletionStatus>(
      `/v1/admin/account-lifecycle/users/${encodeURIComponent(userId)}/deletion-status`,
      { method: "GET" },
    );
  }

  retryAdminAccountDeletion(
    eventId: string,
    reason: string,
  ): Promise<{ status: string; message: string }> {
    return this.request<{ status: string; message: string }>(
      `/v1/admin/account-lifecycle/jobs/${encodeURIComponent(eventId)}/retry`,
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      },
    );
  }

  updateAdminUserRole(
    userId: string,
    payload: UpdateUserRoleRequest,
  ): Promise<UpdateUserRoleResponse> {
    return this.request<UpdateUserRoleResponse>(API_ENDPOINTS.admin.updateRole(userId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  updateAdminUserPlan(
    userId: string,
    payload: UpdateUserPlanRequest,
  ): Promise<UpdateUserPlanResponse> {
    return this.request<UpdateUserPlanResponse>(API_ENDPOINTS.admin.updatePlan(userId), {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
  }

  listAdminEscalations(params?: {
    limit?: number;
    offset?: number;
  }): Promise<AdminEscalationItem[]> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminEscalationItem[]>(`${API_ENDPOINTS.admin.escalations}${suffix}`, {
      method: "GET",
    });
  }

  getAdminStats(): Promise<AdminPlatformStats> {
    return this.request<AdminPlatformStats>(API_ENDPOINTS.admin.stats, { method: "GET" });
  }

  getAdminTelemetry(limit = 50): Promise<{
    sampled_turns: number;
    total_tokens: number;
    truncated_turns: number;
    models: Record<string, number>;
    recent_turns: Array<{
      id: string;
      model: string;
      total_tokens: number;
      finish_reason: string;
      continuation_count: number;
      response_length: number;
      created_at: string | null;
    }>;
  }> {
    return this.request(`/v1/admin/telemetry?limit=${limit}`, { method: "GET" });
  }

  listAdminPaymentPriceVersions(): Promise<AdminPaymentPriceVersionListResponse> {
    return this.request<AdminPaymentPriceVersionListResponse>(API_ENDPOINTS.admin.paymentPrices, {
      method: "GET",
    });
  }

  createAdminPaymentPriceVersion(
    payload: AdminPaymentPriceVersionCreate,
  ): Promise<AdminPaymentPriceVersion> {
    return this.request<AdminPaymentPriceVersion>(API_ENDPOINTS.admin.paymentPrices, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  listAdminPayments(params?: { limit?: number; offset?: number }): Promise<AdminPaymentItem[]> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminPaymentItem[]>(`${API_ENDPOINTS.admin.payments}${suffix}`, {
      method: "GET",
    });
  }

  checkStuckPayments(olderThanMinutes?: number): Promise<StuckPaymentsResponse> {
    return this.request<StuckPaymentsResponse>(
      API_ENDPOINTS.admin.stuckPaymentsCheck(olderThanMinutes),
      { method: "GET" },
    );
  }

  listMyPayments(params?: { limit?: number; offset?: number }): Promise<PaymentHistoryResponse> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<PaymentHistoryResponse>(`${API_ENDPOINTS.payments.list}${suffix}`, {
      method: "GET",
    });
  }

  getMyAIMonthlySpend(): Promise<AIMonthlySpendStatus> {
    return this.request<AIMonthlySpendStatus>("/v1/me/ai-spend", { method: "GET" });
  }

  listStudentEscalations(params?: {
    status?: string;
    limit?: number;
    offset?: number;
  }): Promise<StudentEscalationListResponse> {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<StudentEscalationListResponse>(
      `${API_ENDPOINTS.student.escalations}${suffix}`,
      { method: "GET" },
    );
  }

  createAdminSchool(payload: AdminSchoolCreateRequest): Promise<AdminSchool> {
    return this.request<AdminSchool>(API_ENDPOINTS.admin.schools, {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  reconcileAdminPayment(
    paymentId: string,
    payload: components["schemas"]["AdminPaymentReconcileRequest"],
  ): Promise<components["schemas"]["AdminPaymentReconcileResponse"]> {
    return this.request<components["schemas"]["AdminPaymentReconcileResponse"]>(
      API_ENDPOINTS.admin.reconcilePayment(paymentId),
      {
        method: "POST",
        body: JSON.stringify(payload),
      },
    );
  }

  getAdminUserRateLimits(userId: string): Promise<AdminUserRateLimitsResponse> {
    return this.request<AdminUserRateLimitsResponse>(API_ENDPOINTS.admin.rateLimits(userId), {
      method: "GET",
    });
  }

  resetAdminUserRateLimits(userId: string): Promise<{ message: string; user_id: string }> {
    return this.request<{ message: string; user_id: string }>(
      API_ENDPOINTS.admin.resetRateLimits(userId),
      { method: "POST" },
    );
  }

  listAdminContactMessages(params?: {
    limit?: number;
    offset?: number;
  }): Promise<AdminContactMessageItem[]> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminContactMessageItem[]>(
      `${API_ENDPOINTS.admin.contactMessages}${suffix}`,
      { method: "GET" },
    );
  }

  listAdminNewsletterSubscribers(params?: {
    limit?: number;
    offset?: number;
  }): Promise<AdminNewsletterSubscriberItem[]> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminNewsletterSubscriberItem[]>(
      `${API_ENDPOINTS.admin.newsletterSubscribers}${suffix}`,
      { method: "GET" },
    );
  }

  listAdminFeedback(params?: { limit?: number; offset?: number }): Promise<AdminFeedbackItem[]> {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return this.request<AdminFeedbackItem[]>(`${API_ENDPOINTS.admin.feedback}${suffix}`, {
      method: "GET",
    });
  }

  getHealthDependencies(): Promise<DependencyHealthResponse> {
    return this.request<DependencyHealthResponse>(API_ENDPOINTS.health.dependencies, {
      method: "GET",
    });
  }

  broadcastAdminNotification(payload: AdminBroadcastRequest): Promise<AdminBroadcastResponse> {
    return this.request<AdminBroadcastResponse>(API_ENDPOINTS.admin.broadcastNotification, {
      method: "POST",
      body: JSON.stringify(payload),
    });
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

    if (response.status === 401 && headers.has("Authorization")) {
      this.onUnauthorized?.();
    }
    if (response.status === 429) this.onRateLimit?.("messages");
    if (!response.ok || !response.body) {
      const friendly =
        response.status === 401
          ? "Your session has expired. Please sign in again."
          : response.status === 429
            ? "You have reached your daily tutor message limit. Please try again later."
            : "The AI tutor is temporarily unavailable. Please try again in a moment.";
      callbacks.onError?.(friendly);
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
          } else if (chunk.type === "step-start") {
            callbacks.onStepStart?.(chunk.step);
          } else if (chunk.type === "tool-call") {
            callbacks.onToolCall?.({
              toolCallId: chunk.toolCallId,
              toolName: chunk.toolName,
            });
          } else if (chunk.type === "tool-result") {
            callbacks.onToolResult?.({
              toolCallId: chunk.toolCallId,
              toolName: chunk.toolName,
              ok: chunk.ok,
            });
          } else if (chunk.type === "tool-status") {
            callbacks.onToolStatus?.({
              toolName: chunk.toolName,
              status: chunk.status,
              message: chunk.message,
            });
          } else if (chunk.type === "activity") {
            callbacks.onActivity?.({
              activityId: chunk.activityId,
              label: chunk.label,
              status: chunk.status,
            });
          } else if (chunk.type === "billing-estimate") {
            if (
              Number.isSafeInteger(chunk.estimatedCredits) &&
              chunk.estimatedCredits >= 0 &&
              Number.isSafeInteger(chunk.includedCredits) &&
              chunk.includedCredits >= 0 &&
              Number.isSafeInteger(chunk.purchasedCredits) &&
              chunk.purchasedCredits >= 0
            ) {
              callbacks.onBillingEstimate?.({
                estimatedCredits: chunk.estimatedCredits,
                includedCredits: chunk.includedCredits,
                purchasedCredits: chunk.purchasedCredits,
                maxOperationCredits: chunk.maxOperationCredits,
              });
            }
          } else if (chunk.type === "step-finish") {
            callbacks.onStepFinish?.(chunk.step, chunk.finishReason);
          } else if (chunk.type === "message-annotations") {
            const first = chunk.annotations[0];
            if (first?.messageId) callbacks.onMessageId?.(first.messageId);
            if (first?.threadTitle) callbacks.onThreadTitle?.(first.threadTitle);
            if (first?.sources?.length) callbacks.onSources?.(first.sources);
            if (first?.citationAudit) callbacks.onCitationAudit?.(first.citationAudit);
          } else if (chunk.type === "error") {
            callbacks.onError?.(chunk.error);
          }
        } catch {
          // Malformed SSE line — skip.
        }
      }
    }
    if (!signal?.aborted) {
      callbacks.onError?.(
        "The connection ended before the tutor finished responding. Please try again.",
      );
    }
    callbacks.onDone?.();
  }
}
