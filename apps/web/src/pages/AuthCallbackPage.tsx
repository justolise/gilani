import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2, AlertCircle } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Button } from "../components/ui";
import { getFriendlyErrorMessage } from "../lib/errors";

interface ParsedCallback {
  code: string | null;
  error: string | null;
}

const PKCE_VERIFIER_KEY = "gilani_google_oauth_code_verifier";

function parseOAuthCallback(): ParsedCallback {
  const searchParams = new URLSearchParams(window.location.search);
  const hashParams = new URLSearchParams(window.location.hash.replace(/^#/, ""));
  const error =
    searchParams.get("error_description") ||
    searchParams.get("error") ||
    hashParams.get("error_description") ||
    hashParams.get("error");

  return {
    code: searchParams.get("code"),
    error,
  };
}

export const AuthCallbackPage: React.FC = () => {
  const { api, setSessionToken, user, loading } = useAuth();
  const navigate = useNavigate();
  const initial = useMemo(() => parseOAuthCallback(), []);
  const exchangeStartedRef = useRef(false);
  const [exchangeError, setExchangeError] = useState<string | null>(null);
  const [exchangeComplete, setExchangeComplete] = useState(false);

  useEffect(() => {
    if (exchangeStartedRef.current || initial.error || !initial.code) return;
    exchangeStartedRef.current = true;

    // Remove the one-time authorization code from browser history immediately.
    window.history.replaceState(null, "", window.location.pathname);

    let codeVerifier: string | null = null;
    try {
      codeVerifier = window.sessionStorage.getItem(PKCE_VERIFIER_KEY);
      window.sessionStorage.removeItem(PKCE_VERIFIER_KEY);
    } catch {
      // A missing verifier is handled below with a safe sign-in error.
    }

    if (!codeVerifier) {
      setExchangeError("Your Google sign-in session expired. Please try again.");
      return;
    }

    void api
      .exchangeGoogleOAuthCode(initial.code, codeVerifier)
      .then((session) => {
        if (!session.access_token) {
          throw new Error("Google sign-in did not return an access token.");
        }
        setSessionToken(session.access_token);
        setExchangeComplete(true);
      })
      .catch((error: unknown) => {
        setExchangeError(
          getFriendlyErrorMessage(error, "Unable to complete Google sign-in. Please try again."),
        );
      });
  }, [api, initial.code, initial.error, setSessionToken]);

  useEffect(() => {
    if (!exchangeComplete || loading || !user) return;
    if (user.onboarding_completed === false) {
      navigate("/onboarding", { replace: true });
      return;
    }
    const destination =
      user.role === "admin" ? "/admin" : user.role === "teacher" ? "/teacher" : "/app";
    navigate(destination, { replace: true });
  }, [exchangeComplete, loading, user, navigate]);

  const displayError =
    initial.error ||
    (!initial.code
      ? "Google sign-in did not return an authorization code. Please try again."
      : exchangeError);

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
              Exchanging the authorization code and loading your workspace.
            </p>
          </>
        )}
      </div>
    </div>
  );
};
