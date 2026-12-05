import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { ThemeProvider } from "./context/ThemeContext";
import { AuthProvider } from "./context/AuthContext";
import { AppLayout } from "./components/AppLayout";
import { ProtectedRoute } from "./components/ProtectedRoute";

import { LoginPage } from "./pages/LoginPage";
import { StudentDashboard } from "./pages/StudentDashboard";
import { TeacherDashboard } from "./pages/TeacherDashboard";
import { AdminDashboard } from "./pages/AdminDashboard";
import { TutorPage } from "./pages/TutorPage";
import { NotesPage } from "./pages/NotesPage";
import { QuizzesPage } from "./pages/QuizzesPage";
import { PlannerPage } from "./pages/PlannerPage";
import { SettingsPage } from "./pages/SettingsPage";
import { NotificationsPage } from "./pages/NotificationsPage";
import { BillingPage } from "./pages/BillingPage";
import { ProfilePage } from "./pages/ProfilePage";
import { StudentEscalationsPage } from "./pages/StudentEscalationsPage";
import { TeacherEscalationsPage } from "./pages/TeacherEscalationsPage";
import { AdminUsersPage } from "./pages/AdminUsersPage";

export const App: React.FC = () => {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            {/* Public Authentication Routes */}
            <Route path="/login" element={<LoginPage />} />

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
              <Route path="notifications" element={<NotificationsPage />} />
              <Route path="billing" element={<BillingPage />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="settings" element={<SettingsPage />} />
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
              <Route path="notifications" element={<NotificationsPage />} />
              <Route path="profile" element={<ProfilePage />} />
              <Route path="settings" element={<SettingsPage />} />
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
              <Route path="roles" element={<AdminUsersPage />} />
              <Route path="escalations" element={<TeacherEscalationsPage />} />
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
        </AuthProvider>
      </BrowserRouter>
    </ThemeProvider>
  );
};

export default App;
