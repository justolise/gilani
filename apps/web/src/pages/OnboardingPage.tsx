import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { GraduationCap, BookOpen, UserCheck, ArrowRight, Loader2 } from "lucide-react";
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
  const [role, setRole] = useState<"student" | "teacher">("student");
  const [levelId, setLevelId] = useState<string>(() => inferLevelFromCurriculum(user?.curriculum, user?.grade_level));
  const [curriculum, setCurriculum] = useState(user?.curriculum || "KCSE");
  const [customCurriculum, setCustomCurriculum] = useState("");
  const [gradeLevel, setGradeLevel] = useState(user?.grade_level || "");
  const [is18Plus, setIs18Plus] = useState(true);
  const [guardianConsent, setGuardianConsent] = useState(false);
  const [guardianName, setGuardianName] = useState("");
  const [guardianEmail, setGuardianEmail] = useState("");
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

    if (!is18Plus) {
      if (role === "teacher") {
        setError("Teachers and tutors must be at least 18 years old.");
        return;
      }
      if (!guardianConsent) {
        setError("Parent or legal guardian consent is required for learners under 18.");
        return;
      }
      if (guardianName.trim().length < 2) {
        setError("Please enter your parent or legal guardian's full name.");
        return;
      }
      if (!guardianEmail.includes("@")) {
        setError("Please enter a valid parent or legal guardian email address.");
        return;
      }
    }

    setSubmitting(true);
    try {
      await api.completeProfile({
        display_name: trimmedName,
        role,
        ...(role === "student"
          ? {
              curriculum: finalCurriculum,
              grade_level: gradeLevel.trim() || undefined,
            }
          : {}),
        age_confirmed_18_plus: is18Plus,
        guardian_consent: is18Plus ? false : guardianConsent,
        guardian_name: is18Plus ? undefined : guardianName.trim(),
        guardian_email: is18Plus ? undefined : guardianEmail.trim(),
      });

      // Track successful onboarding only after the API confirms profile completion.
      trackAnalyticsEvent("onboarding_completed", { role });

      // Count only newly created student accounts after profile completion succeeds.
      if (isNewUser && role === "student") {
        trackAnalyticsEvent("sign_up", { method: signupMethod ?? "unknown" });
      }
      clearNewUserFlag();

      await refreshUser();
      toast.success("Welcome to GilaniAI! Your profile is ready.");
      navigate(role === "teacher" ? "/teacher" : "/app", { replace: true });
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

          <div className="space-y-2">
            <label className="block text-xs font-semibold text-foreground">I am a</label>
            <div className="grid grid-cols-2 gap-3">
              <button
                type="button"
                onClick={() => setRole("student")}
                className={cn(
                  "flex flex-col items-start gap-1.5 rounded-xl border p-3.5 text-left transition-all cursor-pointer",
                  role === "student"
                    ? "border-primary bg-primary/8 ring-2 ring-primary/20"
                    : "border-border bg-background hover:bg-surface-muted",
                )}
              >
                <BookOpen className="size-4 text-primary" />
                <span className="text-sm font-semibold text-foreground">Learner / Student</span>
                <span className="text-[11px] text-foreground-muted">
                  AI tutor, quizzes, notes &amp; study planner
                </span>
              </button>
              <button
                type="button"
                onClick={() => {
                  setRole("teacher");
                  setIs18Plus(true);
                }}
                className={cn(
                  "flex flex-col items-start gap-1.5 rounded-xl border p-3.5 text-left transition-all cursor-pointer",
                  role === "teacher"
                    ? "border-primary bg-primary/8 ring-2 ring-primary/20"
                    : "border-border bg-background hover:bg-surface-muted",
                )}
              >
                <UserCheck className="size-4 text-primary" />
                <span className="text-sm font-semibold text-foreground">Educator / Lecturer</span>
                <span className="text-[11px] text-foreground-muted">
                  Review escalations &amp; guide learners
                </span>
              </button>
            </div>
          </div>

          {role === "student" && (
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
          )}

          <div className="space-y-3 rounded-xl border border-border bg-background/60 p-4">
            <div className="space-y-1">
              <p className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
                Age &amp; Guardian Consent (Minimum age: 18)
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                <button
                  type="button"
                  onClick={() => setIs18Plus(true)}
                  className={cn(
                    "rounded-lg border px-3 py-2 text-left text-xs font-medium transition-colors",
                    is18Plus
                      ? "border-primary bg-primary/10 text-foreground"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground",
                  )}
                >
                  I am 18 years or older
                </button>
                <button
                  type="button"
                  disabled={role === "teacher"}
                  onClick={() => setIs18Plus(false)}
                  className={cn(
                    "rounded-lg border px-3 py-2 text-left text-xs font-medium transition-colors",
                    !is18Plus
                      ? "border-primary bg-primary/10 text-foreground"
                      : "border-border bg-surface text-foreground-muted hover:text-foreground",
                    role === "teacher" && "opacity-50 cursor-not-allowed",
                  )}
                >
                  Under 18 (Guardian consent)
                </button>
              </div>
              {role === "teacher" && (
                <p className="text-[11px] text-foreground-muted">
                  Teachers and tutors must be at least 18 years old.
                </p>
              )}
            </div>

            {!is18Plus && role === "student" && (
              <div className="space-y-3 pt-2 border-t border-border">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <Input
                    label="Parent / Guardian Full Name"
                    placeholder="e.g. Jane Wanjiku"
                    value={guardianName}
                    onChange={(e) => setGuardianName(e.target.value)}
                    maxLength={120}
                    required
                  />
                  <Input
                    label="Parent / Guardian Email"
                    type="email"
                    placeholder="guardian@example.com"
                    value={guardianEmail}
                    onChange={(e) => setGuardianEmail(e.target.value)}
                    maxLength={320}
                    required
                  />
                </div>
                <label className="flex items-start gap-2.5 text-xs text-foreground-muted cursor-pointer">
                  <input
                    type="checkbox"
                    checked={guardianConsent}
                    onChange={(e) => setGuardianConsent(e.target.checked)}
                    className="mt-0.5 h-4 w-4 rounded border-border accent-primary"
                  />
                  <span>
                    My parent or legal guardian has reviewed and consents to my use of GilaniAI
                    under the Terms of Service and Privacy Policy.
                  </span>
                </label>
              </div>
            )}
          </div>

          <Button
            type="submit"
            variant="primary"
            size="lg"
            disabled={
              submitting ||
              displayName.trim().length < 2 ||
              (!is18Plus &&
                (!guardianConsent ||
                  guardianName.trim().length < 2 ||
                  !guardianEmail.includes("@")))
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
                <span>Continue to workspace</span>
                <ArrowRight className="size-4" />
              </>
            )}
          </Button>
        </form>
      </div>
    </div>
  );
};
