import React from "react";
import { BrowserRouter, Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import { AppLayout } from "./components/AppLayout";
import { ProtectedRoute } from "./components/ProtectedRoute";

import { LoginPage } from "./pages/LoginPage";
import { TutorPage } from "./pages/TutorPage";
import { NotesPage } from "./pages/NotesPage";
import { QuizzesPage } from "./pages/QuizzesPage";
import { PlannerPage } from "./pages/PlannerPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TeacherEscalationsPage } from "./pages/TeacherEscalationsPage";
import { AdminUsersPage } from "./pages/AdminUsersPage";

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          {/* Public Authentication */}
          <Route path="/login" element={<LoginPage />} />

          {/* Protected Application Routes */}
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/tutor" replace />} />
            <Route path="tutor" element={<TutorPage />} />
            <Route path="notes" element={<NotesPage />} />
            <Route path="quizzes" element={<QuizzesPage />} />
            <Route path="planner" element={<PlannerPage />} />
            <Route path="settings" element={<SettingsPage />} />

            {/* Teacher Role Route */}
            <Route
              path="teacher/escalations"
              element={
                <ProtectedRoute requiredRole="teacher">
                  <TeacherEscalationsPage />
                </ProtectedRoute>
              }
            />

            {/* Admin Role Route */}
            <Route
              path="admin/users"
              element={
                <ProtectedRoute requiredRole="admin">
                  <AdminUsersPage />
                </ProtectedRoute>
              }
            />
          </Route>

          {/* Catch-all redirect */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
};

export default App;
