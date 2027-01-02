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
    dependencies: "/health/dependencies",
  },
  auth: {
    sendOtp: "/v1/auth/otp/send",
    verifyOtp: "/v1/auth/otp/verify",
    completeProfile: "/v1/auth/complete-profile",
    guardianConsentRequest: "/v1/auth/guardian-consent/request",
    guardianConsentConfirm: "/v1/auth/guardian-consent/confirm",
    refresh: "/v1/auth/refresh",
    logout: "/v1/auth/logout",
    googleOAuth: "/v1/auth/google",
    googleExchange: "/v1/auth/google/exchange",
  },
  identity: { me: "/v1/me" },
  threads: {
    list: "/v1/threads",
    create: "/v1/threads",
    get: (id: string) => `/v1/threads/${id}`,
    update: (id: string) => `/v1/threads/${id}`,
    delete: (id: string) => `/v1/threads/${id}`,
    messages: (threadId: string) => `/v1/threads/${threadId}/messages`,
    generateTitle: (threadId: string) => `/v1/threads/${threadId}/title`,
    editMessage: (threadId: string, messageId: string) =>
      `/v1/threads/${threadId}/messages/${messageId}`,
    deleteMessage: (threadId: string, messageId: string) =>
      `/v1/threads/${threadId}/messages/${messageId}`,
    feedback: (threadId: string, messageId: string) =>
      `/v1/threads/${threadId}/messages/${messageId}/feedback`,
    escalate: (threadId: string) => `/v1/threads/${threadId}/escalate`,
  },
  chat: {
    sendMessage: (threadId: string) => `/v1/chat/${threadId}/message`,
    uploadAttachment: "/v1/chat/attachments/upload",
  },
  notes: {
    upload: "/v1/notes/upload",
    list: "/v1/notes",
    get: (id: string) => `/v1/notes/${id}`,
    delete: (id: string) => `/v1/notes/${id}`,
    retry: (id: string) => `/v1/notes/${id}/retry`,
  },
  quizzes: {
    options: "/v1/quizzes/options",
    list: "/v1/quizzes",
    progress: "/v1/quizzes/progress",
    generate: "/v1/quizzes",
    get: (id: string) => `/v1/quizzes/${id}`,
    submitAttempt: (id: string) => `/v1/quizzes/${id}/attempts`,
    checkAnswer: (id: string) => `/v1/quizzes/${id}/answers/check`,
    delete: (id: string) => `/v1/quizzes/${id}`,
  },
  revision: { schedule: "/v1/revision" },
  studyPlans: {
    list: "/v1/study-plans",
    generate: "/v1/study-plans",
    get: (id: string) => `/v1/study-plans/${id}`,
    toggleItem: (itemId: string) => `/v1/study-plans/items/${itemId}`,
    delete: (id: string) => `/v1/study-plans/${id}`,
  },
  teacher: {
    lookup: (email: string) => `/v1/teacher/lookup?email=${encodeURIComponent(email)}`,
    escalations: (params?: { status?: string; limit?: number; offset?: number }) => {
      const qs = new URLSearchParams();
      if (params?.status) qs.set("status", params.status);
      if (params?.limit !== undefined) qs.set("limit", String(params.limit));
      if (params?.offset !== undefined) qs.set("offset", String(params.offset));
      const str = qs.toString();
      return `/v1/teacher/escalations${str ? `?${str}` : ""}`;
    },
    reviewEscalation: (id: string) => `/v1/teacher/escalations/${id}/review`,
    escalationMessages: (id: string) => `/v1/teacher/escalations/${id}/messages`,
    assignments: "/v1/teacher/assignments",
    learners: "/v1/teacher/learners",
    learnerProgress: (studentId: string) =>
      `/v1/teacher/learners/${encodeURIComponent(studentId)}/progress`,
    schoolRoster: (params?: { search?: string; limit?: number; offset?: number }) => {
      const qs = new URLSearchParams();
      if (params?.search) qs.set("search", params.search);
      if (params?.limit !== undefined) qs.set("limit", String(params.limit));
      if (params?.offset !== undefined) qs.set("offset", String(params.offset));
      return `/v1/teacher/school/roster${qs.toString() ? `?${qs.toString()}` : ""}`;
    },
    revokeAssignment: (id: string) => `/v1/teacher/assignments/${id}/revoke`,
    application: "/v1/teacher/application",
    schools: (search?: string) =>
      `/v1/teacher/schools${search ? `?search=${encodeURIComponent(search)}` : ""}`,
    applications: "/v1/teacher/applications",
    updateApplication: (id: string) => `/v1/teacher/applications/${id}`,
    withdrawApplication: (id: string) => `/v1/teacher/applications/${id}/withdraw`,
  },
  student: {
    teacherAssignments: "/v1/student/teacher-assignments",
    teacherAssignment: (id: string) => `/v1/student/teacher-assignments/${id}`,
    endTeacherAssignment: (id: string) => `/v1/student/teacher-assignments/${id}/end`,
    schools: (params?: { search?: string; limit?: number; offset?: number }) => {
      const qs = new URLSearchParams();
      if (params?.search) qs.set("search", params.search);
      if (params?.limit !== undefined) qs.set("limit", String(params.limit));
      if (params?.offset !== undefined) qs.set("offset", String(params.offset));
      return `/v1/student/schools${qs.toString() ? `?${qs.toString()}` : ""}`;
    },
    schoolMemberships: "/v1/student/school-memberships",
    withdrawSchoolMembership: (id: string) => `/v1/student/school-memberships/${id}/withdraw`,
    escalations: "/v1/student/escalations",
  },
  payments: {
    list: "/v1/payments",
    mpesaInitiate: "/v1/payments/mpesa/initiate",
    mpesaCallback: "/v1/payments/mpesa/callback",
    wallet: "/v1/payments/wallet",
    aiUsage: "/v1/payments/ai-usage",
    plans: "/v1/payments/plans",
    status: (id: string) => `/v1/payments/${id}`,
    invoice: (id: string) => `/v1/payments/${id}/invoice`,
  },
  rateLimits: { status: "/v1/rate-limits/status" },
  resources: {
    list: "/v1/resources",
    restricted: "/v1/resources/restricted",
    get: (id: string) => `/v1/resources/${id}`,
    download: (id: string) => `/v1/resources/${id}/download`,
  },
  admin: {
    paymentPrices: "/v1/admin/payment-prices",
    aiBilling: {
      models: "/v1/admin/ai-billing/models",
      model: (id: string) => `/v1/admin/ai-billing/models/${id}`,
      modelPrices: (id: string) => `/v1/admin/ai-billing/models/${id}/prices`,
      plans: "/v1/admin/ai-billing/plans",
      plan: (key: string) => `/v1/admin/ai-billing/plans/${encodeURIComponent(key)}`,
      usage: "/v1/admin/ai-billing/usage",
      reservationsForReview: "/v1/admin/ai-billing/reservations/review",
      writeOffReservation: (id: string) => `/v1/admin/ai-billing/reservations/${id}/write-off`,
      releaseUnusedReservation: (id: string) =>
        `/v1/admin/ai-billing/reservations/${id}/release-unused`,
      resolveReviewedReservation: (id: string) =>
        `/v1/admin/ai-billing/reservations/${id}/resolve-review`,
      routingPolicies: "/v1/admin/ai/routing-policies",
      providerInvoices: "/v1/admin/ai-billing/provider-invoices",
      providerSpendLimits: "/v1/admin/ai-billing/spend-limits",
      providerSpendLimit: (providerKey: string) =>
        `/v1/admin/ai-billing/spend-limits/${encodeURIComponent(providerKey)}`,
      providerInvoiceReconciliation: (id: string) =>
        `/v1/admin/ai-billing/provider-invoices/${id}/reconciliation`,
    },
    resources: "/v1/admin/resources",
    resource: (id: string) => `/v1/admin/resources/${id}`,
    users: "/v1/admin/users",
    updateRole: (userId: string) => `/v1/admin/users/${userId}/role`,
    updateStatus: (userId: string) => `/v1/admin/users/${userId}/status`,
    updatePlan: (userId: string) => `/v1/admin/users/${userId}/plan`,
    auditLogs: "/v1/admin/audit-logs",
    notificationHealth: "/v1/admin/notification-health",
    activityReport: "/v1/admin/reports/activity",
    requestAccountDeletion: (userId: string) =>
      `/v1/admin/account-lifecycle/users/${userId}/request-deletion`,
    teacherApplications: "/v1/admin/teachers/applications",
    teacherApplication: (id: string) => `/v1/admin/teachers/applications/${id}`,
    schools: "/v1/admin/teachers/schools",
    school: (id: string) => `/v1/admin/teachers/schools/${id}`,
    schoolMemberships: (params?: { status?: string; limit?: number; offset?: number }) => {
      const qs = new URLSearchParams();
      if (params?.status) qs.set("status", params.status);
      if (params?.limit !== undefined) qs.set("limit", String(params.limit));
      if (params?.offset !== undefined) qs.set("offset", String(params.offset));
      return `/v1/admin/teachers/school-memberships${qs.toString() ? `?${qs.toString()}` : ""}`;
    },
    schoolMembership: (id: string) => `/v1/admin/teachers/school-memberships/${id}`,
    escalations: "/v1/admin/escalations",
    payments: "/v1/admin/payments",
    reconcilePayment: (paymentId: string) => `/v1/admin/payments/${paymentId}/reconcile`,
    rateLimits: (userId: string) => `/v1/admin/rate-limits/${userId}`,
    resetRateLimits: (userId: string) => `/v1/admin/rate-limits/${userId}/reset`,
    stats: "/v1/admin/stats",
    contactMessages: "/v1/admin/contact-messages",
    newsletterSubscribers: "/v1/admin/newsletter-subscribers",
    feedback: "/v1/admin/feedback",
    broadcastNotification: "/v1/admin/notifications/broadcast",
    stuckPaymentsCheck: (olderThanMinutes?: number) =>
      `/v1/admin/payments/stuck-check${olderThanMinutes ? `?older_than_minutes=${olderThanMinutes}` : ""}`,
  },
  communications: {
    contact: "/v1/contact",
    newsletterSubscribe: "/v1/newsletter/subscribe",
  },
  notifications: {
    list: "/v1/notifications",
    markRead: "/v1/notifications/mark-read",
    delete: (id: string) => `/v1/notifications/${id}`,
    clearAll: "/v1/notifications",
    pushPublicKey: "/v1/notifications/push/public-key",
    pushSubscribe: "/v1/notifications/push/subscribe",
    pushUnsubscribe: "/v1/notifications/push/unsubscribe",
    digest: "/v1/notifications/digest",
    sendEmail: "/v1/notifications/email",
  },
  search: { query: "/v1/search" },
  settings: {
    get: "/v1/settings",
    update: "/v1/settings",
    clearChat: "/v1/settings/clear-chat",
    export: "/v1/settings/export",
    exportArchive: "/v1/settings/export/archive",
    requestDeletion: "/v1/settings/request-deletion",
    confirmDeletion: "/v1/settings/confirm-deletion",
    events: "/v1/settings/events",
  },
} as const;
