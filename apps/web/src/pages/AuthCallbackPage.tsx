import React, { useEffect, useMemo, useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2, AlertCircle } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Button } from "../components/ui";

interface ParsedCallback {
  accessToken: string | null;
  error: string | null;
}

function parseOAuthCallback(): ParsedCallback {
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const searchParams = new URLSearchParams(window.location.search);

  const errDesc =
    hashParams.get("error_description") ||
    searchParams.get("error_description") ||
    hashParams.get("error") ||
    searchParams.get("error");

  if (errDesc) {
    return { accessToken: null, error: errDesc };
  }

  const accessToken = hashParams.get("access_token");
  if (!accessToken) {
    return {
      accessToken: null,
      error: "Google sign-in did not return a valid session token. Please try again.",
    };
  }

  return { accessToken, error: null };
}

export const AuthCallbackPage: React.FC = () => {
  const { setSessionToken, user, loading, token } = useAuth();
  const navigate = useNavigate();
  const initial = useMemo(() => parseOAuthCallback(), []);
  const appliedRef = useRef(false);

  useEffect(() => {
    if (!initial.accessToken || appliedRef.current) return;
    appliedRef.current = true;
    // Remove sensitive token fragments from browser history immediately
    window.history.replaceState(null, "", window.location.pathname);
    setSessionToken(initial.accessToken);
  }, [initial.accessToken, setSessionToken]);

  useEffect(() => {
    if (!initial.accessToken || loading || !user) return;
    if (user.onboarding_completed === false) {
      navigate("/onboarding", { replace: true });
      return;
    }
    const dest = user.role === "admin" ? "/admin" : user.role === "teacher" ? "/teacher" : "/app";
    navigate(dest, { replace: true });
  }, [initial.accessToken, loading, user, navigate]);

  const sessionFailed = Boolean(initial.accessToken) && !loading && !user && !token;
  const displayError =
    initial.error ||
    (sessionFailed ? "Unable to verify your Google session. Please try signing in again." : null);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-6">
      <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-8 text-center shadow-sm space-y-4">
        {displayError ? (
          <>
            <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-danger/10 text-danger">
              <AlertCircle className="h-5 w-5" />
            </div>
            <h1 className="text-lg font-bold font-serif text-foreground">Sign-in incomplete</h1>
            <p className="text-xs text-foreground-muted">{displayError}</p>
            <Link to="/login" className="inline-block pt-2">
              <Button variant="primary" size="sm">
                Back to Sign In
              </Button>
            </Link>
          </>
        ) : (
          <>
            <Loader2 className="mx-auto h-7 w-7 animate-spin text-primary" />
            <h1 className="text-lg font-bold font-serif text-foreground">
              Completing Google sign-in…
            </h1>
            <p className="text-xs text-foreground-muted">
              Verifying your account and loading your workspace.
            </p>
          </>
        )}
      </div>
    </div>
  );
};
