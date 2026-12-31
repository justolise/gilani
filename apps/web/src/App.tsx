import React, { Suspense, lazy, useEffect, useState } from "react";
import { Analytics } from "@vercel/analytics/react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ThemeProvider } from "./context/ThemeContext";
import { ToastProvider } from "./context/ToastContext";
import { AuthProvider } from "./context/AuthContext";
import { AppLayout } from "./components/AppLayout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { Loader } from "./components/ui";
import { CookieConsentManager } from "./components/CookieConsentManager";
import { getAnalyticsConsent, loadGoogleTagManager } from "./lib/analytics";

const LoginPage = lazy(() => import("./pages/LoginPage").then((m) => ({ default: m.LoginPage })));
const AuthCallbackPage = lazy(() =>
  import("./pages/AuthCallbackPage").then((m) => ({ default: m.AuthCallbackPage })),
);
const OnboardingPage = lazy(() =>
  import("./pages/OnboardingPage").then((m) => ({ default: m.OnboardingPage })),
);
const GuardianConsentPage = lazy(() =>
  import("./pages/GuardianConsentPage").then((m) => ({ default: m.GuardianConsentPage })),
);
const StudentDashboard = lazy(() =>
  import("./pages/StudentDashboard").then((m) => ({ default: m.StudentDashboard })),
);
const TeacherDashboard = lazy(() =>
  import("./pages/TeacherDashboard").then((m) => ({ default: m.TeacherDashboard })),
);
const TeacherApplicationPage = lazy(() =>
  import("./pages/TeacherApplicationPage").then((m) => ({ default: m.TeacherApplicationPage })),
);
const AdminTeachersPage = lazy(() =>
  import("./pages/AdminTeachersPage").then((m) => ({ default: m.AdminTeachersPage })),
);
const AdminDashboard = lazy(() =>
  import("./pages/AdminDashboard").then((m) => ({ default: m.AdminDashboard })),
);
const TutorPage = lazy(() => import("./pages/TutorPage").then((m) => ({ default: m.TutorPage })));
const NotesPage = lazy(() => import("./pages/NotesPage").then((m) => ({ default: m.NotesPage })));
const QuizzesPage = lazy(() =>
  import("./pages/QuizzesPage").then((m) => ({ default: m.QuizzesPage })),
);
const PlannerPage = lazy(() =>
  import("./pages/PlannerPage").then((m) => ({ default: m.PlannerPage })),
);
const SettingsPage = lazy(() =>
  import("./pages/SettingsPage").then((m) => ({ default: m.SettingsPage })),
);
const NotificationsPage = lazy(() =>
  import("./pages/NotificationsPage").then((m) => ({ default: m.NotificationsPage })),
);
const BillingPage = lazy(() =>
  import("./pages/BillingPage").then((m) => ({ default: m.BillingPage })),
);
const ProfilePage = lazy(() =>
  import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage })),
);
const StudentEscalationsPage = lazy(() =>
  import("./pages/StudentEscalationsPage").then((m) => ({ default: m.StudentEscalationsPage })),
);
const TeacherEscalationsPage = lazy(() =>
  import("./pages/TeacherEscalationsPage").then((m) => ({ default: m.TeacherEscalationsPage })),
);
const TeacherAssignmentsPage = lazy(() =>
  import("./pages/TeacherAssignmentsPage").then((m) => ({ default: m.TeacherAssignmentsPage })),
);
const StudentTeachersPage = lazy(() =>
  import("./pages/StudentTeachersPage").then((m) => ({ default: m.StudentTeachersPage })),
);
const StudentSchoolPage = lazy(() =>
  import("./pages/StudentSchoolPage").then((m) => ({ default: m.StudentSchoolPage })),
);
const AdminUsersPage = lazy(() =>
  import("./pages/AdminUsersPage").then((m) => ({ default: m.AdminUsersPage })),
);
const AdminAuditLogsPage = lazy(() =>
  import("./pages/AdminAuditLogsPage").then((m) => ({ default: m.AdminAuditLogsPage })),
);
const AdminEscalationsPage = lazy(() =>
  import("./pages/AdminEscalationsPage").then((m) => ({ default: m.AdminEscalationsPage })),
);
const AdminPaymentsPage = lazy(() =>
  import("./pages/AdminPaymentsPage").then((m) => ({ default: m.AdminPaymentsPage })),
);
const AdminCommunicationsPage = lazy(() =>
  import("./pages/AdminCommunicationsPage").then((m) => ({ default: m.AdminCommunicationsPage })),
);
const AdminAIBillingPage = lazy(() =>
  import("./pages/AdminAIBillingPage").then((m) => ({ default: m.AdminAIBillingPage })),
);
const AdminResourcesPage = lazy(() =>
  import("./pages/AdminResourcesPage").then((m) => ({ default: m.AdminResourcesPage })),
);

const RouteFallback: React.FC = () => (
  <div className="flex min-h-[50vh] items-center justify-center p-6">
    <Loader text="Loading view..." />
  </div>
);

const AnalyticsWhenConsented: React.FC = () => {
  const [enabled, setEnabled] = useState(() => getAnalyticsConsent() === true);

  useEffect(() => {
    const update = (event: Event) => {
      const detail = (event as CustomEvent<{ analytics: boolean }>).detail;
      setEnabled(detail?.analytics === true);
      if (detail?.analytics === true) loadGoogleTagManager();
    };
    window.addEventListener("gilani:analytics-consent-changed", update);
    return () => window.removeEventListener("gilani:analytics-consent-changed", update);
  }, []);

  return enabled ? <Analytics /> : null;
};

export const App: React.FC = () => {
  return (
    <ErrorBoundary>
      <ThemeProvider>
        <ToastProvider>
          <BrowserRouter>
            <AuthProvider>
              <Suspense fallback={<RouteFallback />}>
                <Routes>
                  {/* Public Authentication Routes */}
                  <Route path="/login" element={<LoginPage />} />
                  <Route path="/auth/callback" element={<AuthCallbackPage />} />
                  <Route path="/guardian-consent" element={<GuardianConsentPage />} />
                  <Route
                    path="/onboarding"
                    element={
                      <ProtectedRoute allowIncompleteOnboarding>
                        <OnboardingPage />
                      </ProtectedRoute>
                    }
                  />

                  {/* ─── Student Routes (/app/*) ──────────────────────────────── */}
                  <Route
                    path="/app"
                    element={
                      <ProtectedRoute requiredRole="student">
                        <AppLayout />
                      </ProtectedRoute>
                    }
                  >
                    <Route index element={<StudentDashboard />} />
                    <Route path="chat" element={<TutorPage />} />
                    <Route path="chat/:threadId" element={<TutorPage />} />
                    <Route path="notes" element={<NotesPage />} />
                    <Route path="notes/:noteId" element={<NotesPage />} />
                    <Route path="quizzes" element={<QuizzesPage />} />
                    <Route path="quizzes/:quizId" element={<QuizzesPage />} />
                    <Route path="planner" element={<PlannerPage />} />
                    <Route path="escalations" element={<StudentEscalationsPage />} />
                    <Route path="teachers" element={<StudentTeachersPage />} />
                    <Route path="school" element={<StudentSchoolPage />} />
                    <Route path="notifications" element={<NotificationsPage />} />
                    <Route path="billing" element={<BillingPage />} />
                    <Route path="profile" element={<ProfilePage />} />
                    <Route path="settings" element={<SettingsPage />} />
                    <Route path="teacher-application" element={<TeacherApplicationPage />} />
                  </Route>

                  {/* ─── Teacher Routes (/teacher/*) ──────────────────────────── */}
                  <Route
                    path="/teacher"
                    element={
                      <ProtectedRoute requiredRole="teacher">
                        <AppLayout />
                      </ProtectedRoute>
                    }
                  >
                    <Route index element={<TeacherDashboard />} />
                    <Route path="escalations" element={<TeacherEscalationsPage />} />
                    <Route path="escalations/:escalationId" element={<TeacherEscalationsPage />} />
                    <Route path="learners" element={<TeacherAssignmentsPage />} />
                    <Route path="notifications" element={<NotificationsPage />} />
                    <Route path="profile" element={<ProfilePage />} />
                    <Route path="settings" element={<SettingsPage />} />
                    <Route path="affiliation" element={<TeacherApplicationPage />} />
                  </Route>

                  {/* ─── Admin Routes (/admin/*) ──────────────────────────────── */}
                  <Route
                    path="/admin"
                    element={
                      <ProtectedRoute requiredRole="admin">
                        <AppLayout />
                      </ProtectedRoute>
                    }
                  >
                    <Route index element={<AdminDashboard />} />
                    <Route path="users" element={<AdminUsersPage />} />
                    <Route path="audit" element={<AdminAuditLogsPage />} />
                    <Route path="roles" element={<AdminUsersPage />} />
                    <Route path="teachers" element={<AdminTeachersPage />} />
                    <Route path="escalations" element={<AdminEscalationsPage />} />
                    <Route path="payments" element={<AdminPaymentsPage />} />
                    <Route path="ai-billing" element={<AdminAIBillingPage />} />
                    <Route path="communications" element={<AdminCommunicationsPage />} />
                    <Route path="resources" element={<AdminResourcesPage />} />
                    <Route path="settings" element={<SettingsPage />} />
                  </Route>

                  {/* ─── Backward-Compatible Redirects ────────────────────────── */}
                  <Route path="/tutor" element={<Navigate to="/app/chat" replace />} />
                  <Route path="/notes" element={<Navigate to="/app/notes" replace />} />
                  <Route path="/quizzes" element={<Navigate to="/app/quizzes" replace />} />
                  <Route path="/planner" element={<Navigate to="/app/planner" replace />} />
                  <Route path="/settings" element={<Navigate to="/app/settings" replace />} />

                  {/* Default root navigation */}
                  <Route path="/" element={<Navigate to="/app" replace />} />

                  {/* Catch-all */}
                  <Route path="*" element={<Navigate to="/app" replace />} />
                </Routes>
              </Suspense>
              <CookieConsentManager />
            </AuthProvider>
            <AnalyticsWhenConsented />
          </BrowserRouter>
        </ToastProvider>
      </ThemeProvider>
    </ErrorBoundary>
  );
};

export default App;
