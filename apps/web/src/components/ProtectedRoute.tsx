import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { Loader2 } from "lucide-react";
import { useAuth } from "../context/useAuth";

interface ProtectedRouteProps {
  children: React.ReactNode;
  requiredRole?: "student" | "teacher" | "admin";
  allowIncompleteOnboarding?: boolean;
}

export const ProtectedRoute: React.FC<ProtectedRouteProps> = ({
  children,
  requiredRole,
  allowIncompleteOnboarding = false,
}) => {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <div className="flex flex-col items-center gap-4">
          <img
            src="/icons/icon-192.png"
            alt="GilaniAI"
            className="h-12 w-12 rounded-2xl shadow-sm"
          />
          <Loader2 className="h-5 w-5 animate-spin text-primary" />
          <p className="text-xs text-foreground-muted">Loading your workspace…</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (user.onboarding_completed === false && !allowIncompleteOnboarding) {
    return <Navigate to="/onboarding" replace />;
  }

  if (requiredRole && user.role !== requiredRole) {
    // Route the user to their own authorized workspace instead of a dead-end
    const fallback =
      user.role === "admin" ? "/admin" : user.role === "teacher" ? "/teacher" : "/app";
    return <Navigate to={fallback} replace />;
  }

  return <>{children}</>;
};
