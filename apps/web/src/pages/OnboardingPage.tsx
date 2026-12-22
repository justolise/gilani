import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { GraduationCap, ArrowRight, Loader2 } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { Button, Input } from "../components/ui";
import { cn } from "../components/ui/cn";
import { getFriendlyErrorMessage } from "../lib/errors";
import { EDUCATION_LEVELS, inferLevelFromCurriculum } from "../lib/education";
import { trackAnalyticsEvent } from "../lib/analytics";

export const OnboardingPage: React.FC = () => {
  const { user, api, refreshUser, loading, isNewUser, signupMethod, clearNewUserFlag } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();

  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [levelId, setLevelId] = useState<string>(() =>
    inferLevelFromCurriculum(user?.curriculum, user?.grade_level),
  );
  const [curriculum, setCurriculum] = useState(user?.curriculum || "KCSE");
  const [customCurriculum, setCustomCurriculum] = useState("");
  const [gradeLevel, setGradeLevel] = useState(user?.grade_level || "");
  const [is18Plus, setIs18Plus] = useState(false);
  const [guardianEmail, setGuardianEmail] = useState("");
  const [guardianRequestSent, setGuardianRequestSent] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const selectedLevel = EDUCATION_LEVELS.find((l) => l.id === levelId) ?? EDUCATION_LEVELS[2];

  useEffect(() => {
    if (!loading && user && user.onboarding_completed) {
      const dest = user.role === "admin" ? "/admin" : user.role === "teacher" ? "/teacher" : "/app";
      navigate(dest, { replace: true });
    }
  }, [user, loading, navigate]);

  const handleLevelChange = (nextLevelId: string) => {
    setLevelId(nextLevelId);
    const nextLevel = EDUCATION_LEVELS.find((l) => l.id === nextLevelId);
    if (nextLevel && nextLevel.curricula.length > 0) {
      setCurriculum(nextLevel.curricula[0].id);
      setCustomCurriculum("");
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    const trimmedName = displayName.trim();
    if (trimmedName.length < 2) {
      setError("Please enter a display name (at least 2 characters).");
      return;
    }

    const finalCurriculum =
      curriculum === "__custom__" ? customCurriculum.trim() || "General" : curriculum;

    if (!is18Plus && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(guardianEmail.trim())) {
      setError("Enter a parent or legal guardian’s email address.");
      return;
    }

    setSubmitting(true);
    try {
      if (!is18Plus) {
        const consent = await api.requestGuardianConsent(guardianEmail.trim());
        if (consent.status === "pending") {
          setGuardianRequestSent(true);
          toast.success(
            "Consent request sent. Your account stays locked until your parent or guardian responds.",
          );
          return;
        }
      }
      await api.completeProfile({
        display_name: trimmedName,
        curriculum: finalCurriculum,
        grade_level: gradeLevel.trim() || undefined,
        age_confirmed_18_plus: is18Plus,
      });

      // Track successful onboarding only after the API confirms profile completion.
      const assignedRole =
        user?.role === "teacher" || user?.role === "admin" ? user.role : "student";
      trackAnalyticsEvent("onboarding_completed", { role: assignedRole });

      // Count only newly created student accounts after profile completion succeeds.
      if (isNewUser && assignedRole === "student") {
        trackAnalyticsEvent("sign_up", { method: signupMethod ?? "unknown" });
      }
      clearNewUserFlag();

      await refreshUser();
      toast.success("Welcome to GilaniAI! Your profile is ready.");
      navigate(
        assignedRole === "admin" ? "/admin" : assignedRole === "teacher" ? "/teacher" : "/app",
        { replace: true },
      );
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(
        err,
        "Could not complete your profile. Please try again.",
      );
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <Loader2 className="h-6 w-6 animate-spin text-primary" />
      </div>
    );
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4 sm:p-6">
      <div className="w-full max-w-xl rounded-2xl border border-border bg-surface p-6 sm:p-8 shadow-sm space-y-6">
        <div className="flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <GraduationCap className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl sm:text-2xl font-bold font-serif text-foreground">
              Complete your profile
            </h1>
            <p className="text-xs text-foreground-muted">
              Personalize GilaniAI for your level, curriculum, or institution.
            </p>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs font-medium text-danger"
          >
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-5">
          <Input
            label="Full name or display name"
            type="text"
            required
            autoFocus
            placeholder="e.g. Amina Wanjiku"
            value={displayName}
            onChange={(e) => {
              setDisplayName(e.target.value);
              if (error) setError(null);
            }}
          />

          <>
            <div className="space-y-2">
              <label
                htmlFor="education-level"
                className="block text-xs font-semibold text-foreground"
              >
                Education Level
              </label>
              <select
                id="education-level"
                value={levelId}
                onChange={(e) => handleLevelChange(e.target.value)}
                className="w-full rounded-xl border border-border bg-background px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
              >
                {EDUCATION_LEVELS.map((lvl) => (
                  <option key={lvl.id} value={lvl.id}>
                    {lvl.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-semibold text-foreground">
                Curriculum, Exam Board, or Program
              </label>
              <div className="grid grid-cols-2 gap-2.5">
                {selectedLevel.curricula.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => setCurriculum(c.id)}
                    className={cn(
                      "rounded-xl border px-3 py-2.5 text-left transition-all cursor-pointer",
                      curriculum === c.id
                        ? "border-primary bg-primary/8 ring-2 ring-primary/20"
                        : "border-border bg-background hover:bg-surface-muted",
                    )}
                  >
                    <div className="text-xs font-semibold text-foreground">{c.label}</div>
                    <div className="text-[11px] text-foreground-muted truncate">{c.desc}</div>
                  </button>
                ))}
                <button
                  type="button"
                  onClick={() => setCurriculum("__custom__")}
                  className={cn(
                    "rounded-xl border px-3 py-2.5 text-left transition-all cursor-pointer",
                    curriculum === "__custom__"
                      ? "border-primary bg-primary/8 ring-2 ring-primary/20"
                      : "border-border bg-background hover:bg-surface-muted",
                  )}
                >
                  <div className="text-xs font-semibold text-foreground">Other / Custom</div>
                  <div className="text-[11px] text-foreground-muted truncate">
                    Any institution, board, or degree
                  </div>
                </button>
              </div>
              {curriculum === "__custom__" && (
                <Input
                  placeholder="e.g. BSc Computer Science, KASNEB CPA, Montessori..."
                  value={customCurriculum}
                  onChange={(e) => setCustomCurriculum(e.target.value)}
                  maxLength={120}
                />
              )}
            </div>

            <div className="space-y-1.5">
              <Input
                label="Class, Year, or Course Level (optional)"
                type="text"
                list="onboarding-class-suggestions"
                placeholder={selectedLevel.classPlaceholder}
                value={gradeLevel}
                onChange={(e) => setGradeLevel(e.target.value)}
                maxLength={120}
              />
              <datalist id="onboarding-class-suggestions">
                {selectedLevel.classSuggestions.map((item) => (
                  <option key={item} value={item} />
                ))}
              </datalist>
            </div>
          </>

          <div className="space-y-3 rounded-xl border border-border bg-background/60 p-4">
            <label className="flex items-start gap-2.5 text-sm text-foreground cursor-pointer">
              <input
                type="checkbox"
                checked={is18Plus}
                onChange={(e) => setIs18Plus(e.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-border accent-primary"
              />
              <span>I am 18 or older.</span>
            </label>
            <p className="text-xs text-foreground-muted">
              Learners under 18 need parent or legal guardian consent before the account can be
              used.
            </p>
            {!is18Plus ? (
              <div className="space-y-2 pt-2">
                <label htmlFor="guardian-email" className="text-sm font-medium">
                  Parent or legal guardian email
                </label>
                <Input
                  id="guardian-email"
                  type="email"
                  autoComplete="email"
                  value={guardianEmail}
                  onChange={(event) => {
                    setGuardianEmail(event.target.value);
                    setGuardianRequestSent(false);
                  }}
                  required
                  placeholder="guardian@example.com"
                  maxLength={320}
                />
                {guardianRequestSent ? (
                  <p role="status" className="text-xs text-foreground-muted">
                    We emailed the consent details and a one-time confirmation link. Sign in again
                    after your guardian responds to finish setup.
                  </p>
                ) : null}
              </div>
            ) : null}
          </div>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            disabled={
              submitting ||
              displayName.trim().length < 2 ||
              (!is18Plus && guardianEmail.trim().length < 5)
            }
            className="w-full flex items-center justify-center gap-2"
          >
            {submitting ? (
              <>
                <Loader2 className="size-4 animate-spin" />
                <span>Saving profile…</span>
              </>
            ) : (
              <>
                <span>{is18Plus ? "Continue to workspace" : "Request guardian consent"}</span>
                <ArrowRight className="size-4" />
              </>
            )}
          </Button>
        </form>
      </div>
    </div>
  );
};
