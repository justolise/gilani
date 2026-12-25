import React, { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { Mail, Phone, KeyRound, ArrowRight, Loader2 } from "lucide-react";
import { Button, Input } from "../components/ui";
import { cn } from "../components/ui/cn";
import { getFriendlyErrorMessage } from "../lib/errors";

type Channel = "email" | "phone";
type Step = "request" | "verify";

interface DetectedDestination {
  channel: Channel;
  normalized: string;
}

const PKCE_VERIFIER_STORAGE_KEY = "gilani_google_oauth_code_verifier";
const PKCE_VERIFIER_ENCRYPTION_KEY_REF = "__gilani_pkce_verifier_crypto_key__";

const getOrCreatePkceStorageKey = async (): Promise<CryptoKey> => {
  const existing = (window as typeof window & {
    [PKCE_VERIFIER_ENCRYPTION_KEY_REF]?: CryptoKey;
  })[PKCE_VERIFIER_ENCRYPTION_KEY_REF];

  if (existing) return existing;

  const key = await window.crypto.subtle.generateKey(
    { name: "AES-GCM", length: 256 },
    false,
    ["encrypt", "decrypt"],
  );

  (window as typeof window & {
    [PKCE_VERIFIER_ENCRYPTION_KEY_REF]?: CryptoKey;
  })[PKCE_VERIFIER_ENCRYPTION_KEY_REF] = key;

  return key;
};

const encryptForSessionStorage = async (plainText: string): Promise<string> => {
  const key = await getOrCreatePkceStorageKey();
  const iv = window.crypto.getRandomValues(new Uint8Array(12));
  const data = new TextEncoder().encode(plainText);
  const encrypted = await window.crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, data);

  const payload = {
    iv: Array.from(iv),
    data: Array.from(new Uint8Array(encrypted)),
  };

  return JSON.stringify(payload);
};

function detectDestination(raw: string): DetectedDestination | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;

  if (trimmed.includes("@")) {
    if (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(trimmed)) {
      return { channel: "email", normalized: trimmed.toLowerCase() };
    }
    return null;
  }

  const compact = trimmed.replace(/[\s()-]/g, "");
  if (/^0[17]\d{8}$/.test(compact)) {
    return { channel: "phone", normalized: `+254${compact.slice(1)}` };
  }
  if (/^254[17]\d{8}$/.test(compact)) {
    return { channel: "phone", normalized: `+${compact}` };
  }
  if (/^\+\d{8,15}$/.test(compact)) {
    return { channel: "phone", normalized: compact };
  }

  return null;
}

export const LoginPage: React.FC = () => {
  const { loginWithOtp, verifyOtp, api, user, loading: authLoading } = useAuth();
  const navigate = useNavigate();

  const [destination, setDestination] = useState("");
  const [resolved, setResolved] = useState<DetectedDestination | null>(null);
  const [otp, setOtp] = useState("");
  const [step, setStep] = useState<Step>("request");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [oauthLoading, setOauthLoading] = useState(false);
  const submittingRef = useRef(false);

  // Redirect if already authenticated
  useEffect(() => {
    if (!authLoading && user) {
      if (user.onboarding_completed === false) {
        navigate("/onboarding", { replace: true });
        return;
      }
      const dest = user.role === "admin" ? "/admin" : user.role === "teacher" ? "/teacher" : "/app";
      navigate(dest, { replace: true });
    }
  }, [user, authLoading, navigate]);

  const liveDetected = detectDestination(destination);

  const handleRequestOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const detected = detectDestination(destination);
    if (!detected) {
      setError(
        "Enter a valid email address or phone number (e.g. you@example.com or 0712 345 678).",
      );
      return;
    }

    setSubmitting(true);
    try {
      await loginWithOtp(detected.normalized, detected.channel);
      setResolved(detected);
      setStep("verify");
      setOtp("");
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Unable to send verification code. Please try again."));
    } finally {
      setSubmitting(false);
    }
  };

  const submitOtpCode = async (code: string) => {
    if (!resolved || code.length !== 6 || submittingRef.current) return;
    submittingRef.current = true;
    setError(null);
    setSubmitting(true);
    try {
      await verifyOtp(resolved.normalized, code, resolved.channel);
      // Navigation happens via the useEffect above once user is set
    } catch (err) {
      setError(
        getFriendlyErrorMessage(err, "Invalid or expired verification code. Please try again."),
      );
    } finally {
      submittingRef.current = false;
      setSubmitting(false);
    }
  };

  const handleVerifyOtp = async (e: React.FormEvent) => {
    e.preventDefault();
    await submitOtpCode(otp);
  };

  const handleGoogleSignIn = async () => {
    setError(null);
    setOauthLoading(true);
    try {
      const redirectTo = `${window.location.origin}/auth/callback`;
      const res = await api.getGoogleOAuthUrl(redirectTo);
      // Keep the PKCE verifier in this tab only; the callback needs it to
      // exchange the one-time authorization code returned by Supabase.
      const encryptedVerifier = await encryptForSessionStorage(res.code_verifier);
      window.sessionStorage.setItem(PKCE_VERIFIER_STORAGE_KEY, encryptedVerifier);
      window.location.assign(res.url);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Unable to start Google sign-in. Please try again."));
      setOauthLoading(false);
    }
  };

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <Loader2 className="h-6 w-6 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-background">
      {/* Left hero panel with student study image (desktop) */}
      <div className="hidden lg:flex lg:w-1/2 flex-col justify-between p-12 text-white relative overflow-hidden bg-slate-950">
        <img
          src="/images/student-studying.jpg"
          alt="Student studying with GilaniAI"
          className="absolute inset-0 h-full w-full object-cover object-center"
        />
        <div className="absolute inset-0 bg-linear-to-t from-slate-950/92 via-slate-950/55 to-slate-950/75" />
        <div className="relative z-10">
          <div className="flex items-center gap-3 mb-12">
            <img
              src="/icons/icon-192.png"
              alt="GilaniAI"
              width={40}
              height={40}
              className="h-10 w-10 rounded-xl shadow-xs"
            />
            <span className="font-serif font-bold text-xl">GilaniAI</span>
          </div>
          <h1 className="text-4xl font-bold font-serif leading-tight mb-4">
            Your AI Academic Tutor for Every Level of Learning
          </h1>
          <p className="text-sm text-white/85 leading-relaxed max-w-sm">
            Socratic tutoring from Primary &amp; Secondary through TVET, University, Postgraduate,
            and Professional studies—with step-by-step derivations, formulas, and diagrams.
          </p>
        </div>
        <div className="relative z-10">
          <p className="text-xs text-white/75">
            Trusted by students, university learners, and educators across Kenya and beyond.
          </p>
        </div>
      </div>

      {/* Right: Auth form */}
      <div className="flex flex-1 flex-col items-center justify-center p-4 sm:p-10">
        <div className="w-full max-w-82.5 sm:max-w-sm space-y-5 sm:space-y-8 rounded-2xl border border-border bg-surface p-5 shadow-sm sm:rounded-none sm:border-0 sm:bg-transparent sm:p-0 sm:shadow-none">
          {/* Mobile hero banner + brand mark */}
          <div className="lg:hidden space-y-4">
            <div className="relative h-36 w-full overflow-hidden rounded-xl border border-border bg-slate-950">
              <img
                src="/images/student-studying.jpg"
                alt="Student studying with GilaniAI"
                className="h-full w-full object-cover object-center"
              />
              <div className="absolute inset-0 bg-linear-to-t from-slate-950/85 via-slate-950/30 to-transparent" />
              <div className="absolute bottom-2.5 left-3 right-3 flex items-center gap-2.5 text-white">
                <img
                  src="/icons/icon-192.png"
                  alt="GilaniAI"
                  width={32}
                  height={32}
                  className="h-8 w-8 rounded-lg shadow-xs shrink-0"
                />
                <div className="min-w-0">
                  <h1 className="text-sm font-serif font-bold leading-tight">GilaniAI</h1>
                  <p className="text-[11px] text-white/80 truncate">
                    AI-Powered Study &amp; Research Tutor
                  </p>
                </div>
              </div>
            </div>
          </div>

          {/* Heading */}
          <div>
            <h2 className="text-xl sm:text-2xl font-bold font-serif text-foreground">
              {step === "request" ? "Sign in to your account" : "Verify your identity"}
            </h2>
            <p className="text-xs text-foreground-muted mt-1">
              {step === "request"
                ? "Enter your email or phone number. We will automatically send a 6-digit code."
                : `A 6-digit code was sent via ${resolved?.channel === "phone" ? "SMS" : "email"} to ${resolved?.normalized || destination}.`}
            </p>
          </div>

          {/* Error state */}
          {error && (
            <div
              role="alert"
              className="rounded-xl border border-danger/30 bg-danger/8 px-4 py-3 text-xs text-danger font-medium"
            >
              {error}
            </div>
          )}

          {/* Step 1: Unified Email / Phone input */}
          {step === "request" && (
            <form onSubmit={handleRequestOtp} className="space-y-5" noValidate>
              <div className="space-y-2">
                <Input
                  label="Email or phone number"
                  type="text"
                  inputMode="email"
                  required
                  autoFocus
                  autoComplete="username"
                  placeholder="you@example.com or 0712 345 678"
                  value={destination}
                  onChange={(e) => {
                    setDestination(e.target.value);
                    if (error) setError(null);
                  }}
                />
                {liveDetected && (
                  <p className="flex items-center gap-1.5 text-[11px] text-foreground-muted">
                    {liveDetected.channel === "email" ? (
                      <>
                        <Mail className="h-3 w-3 text-primary" />
                        <span>Code will be sent to your email</span>
                      </>
                    ) : (
                      <>
                        <Phone className="h-3 w-3 text-primary" />
                        <span>Code will be sent via SMS to {liveDetected.normalized}</span>
                      </>
                    )}
                  </p>
                )}
              </div>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={submitting || oauthLoading || !destination.trim()}
                className="w-full flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Sending code…</span>
                  </>
                ) : (
                  <>
                    <span>Continue</span>
                    <ArrowRight className="h-4 w-4" />
                  </>
                )}
              </Button>

              <div className="relative py-1">
                <div className="absolute inset-0 flex items-center">
                  <span className="w-full border-t border-border" />
                </div>
                <div className="relative flex justify-center text-[11px] uppercase">
                  <span className="bg-background px-2.5 text-foreground-muted">or</span>
                </div>
              </div>

              <Button
                type="button"
                variant="outline"
                size="lg"
                disabled={submitting || oauthLoading}
                onClick={handleGoogleSignIn}
                className="w-full flex items-center justify-center gap-2.5"
              >
                {oauthLoading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Redirecting to Google…</span>
                  </>
                ) : (
                  <>
                    <svg className="h-4 w-4" viewBox="0 0 24 24" aria-hidden="true">
                      <path
                        fill="#4285F4"
                        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                      />
                      <path
                        fill="#34A853"
                        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                      />
                      <path
                        fill="#FBBC05"
                        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                      />
                      <path
                        fill="#EA4335"
                        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                      />
                    </svg>
                    <span>Continue with Google</span>
                  </>
                )}
              </Button>
            </form>
          )}

          {/* Step 2: Verify OTP */}
          {step === "verify" && (
            <form onSubmit={handleVerifyOtp} className="space-y-5" noValidate>
              <div className="space-y-1.5">
                <label htmlFor="otp-input" className="block text-xs font-semibold text-foreground">
                  Verification code
                </label>
                <input
                  id="otp-input"
                  type="text"
                  inputMode="numeric"
                  pattern="[0-9]*"
                  autoComplete="one-time-code"
                  required
                  autoFocus
                  maxLength={6}
                  placeholder="••••••"
                  value={otp}
                  readOnly={submitting}
                  onChange={(e) => {
                    const digits = e.target.value.replace(/\D/g, "").slice(0, 6);
                    setOtp(digits);
                    if (error) setError(null);
                    if (digits.length === 6) {
                      void submitOtpCode(digits);
                    }
                  }}
                  className={cn(
                    "w-full rounded-xl border border-border bg-surface px-4 py-4",
                    "text-center text-3xl font-mono tracking-[0.75em] text-foreground",
                    "placeholder:text-foreground-muted/40 placeholder:tracking-[0.75em]",
                    "focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary transition-colors",
                  )}
                />
                <p className="text-xs text-foreground-muted">
                  Code sent to{" "}
                  <span className="font-semibold text-foreground">
                    {resolved?.normalized || destination}
                  </span>
                </p>
              </div>

              <Button
                type="submit"
                variant="primary"
                size="lg"
                disabled={submitting || otp.length < 6}
                className="w-full flex items-center justify-center gap-2"
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    <span>Verifying…</span>
                  </>
                ) : (
                  <>
                    <KeyRound className="h-4 w-4" />
                    <span>Verify &amp; Sign in</span>
                  </>
                )}
              </Button>

              <button
                type="button"
                onClick={() => {
                  setStep("request");
                  setOtp("");
                  setError(null);
                }}
                className="w-full text-center text-xs text-foreground-muted hover:text-foreground transition-colors pt-1 cursor-pointer"
              >
                ← Use a different email or phone number
              </button>
            </form>
          )}

          <p className="text-center text-[11px] text-foreground-muted leading-relaxed">
            By continuing, you agree to GilaniAI's Terms of Service and Privacy Policy. Student data
            is protected under our privacy commitment.{" "}
            <a
              href={`${import.meta.env.VITE_PUBLIC_SITE_URL || "https://gilaniai.site"}/privacy`}
              className="underline hover:text-foreground"
            >
              Learn more
            </a>
          </p>

          <div className="pt-1 text-center">
            <a
              href={import.meta.env.VITE_PUBLIC_SITE_URL || "https://gilaniai.site"}
              className="inline-flex items-center justify-center gap-1.5 rounded-lg border border-border bg-surface px-3.5 py-2 text-xs font-medium text-foreground-muted hover:bg-surface-muted hover:text-foreground transition-colors"
            >
              <span>← Back to Home</span>
            </a>
          </div>
        </div>
      </div>
    </div>
  );
};
