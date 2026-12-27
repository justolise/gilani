import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import { User, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, Button, Input, Badge, Loader } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";

export const ProfilePage: React.FC = () => {
  const { user, api, refreshUser } = useAuth();
  const toast = useToast();

  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [curriculum, setCurriculum] = useState(user?.curriculum || "");
  const [gradeLevel, setGradeLevel] = useState(user?.grade_level || "");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ type: "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const me = await api.getMe();
        if (!ignore && me) {
          setDisplayName(me.display_name || "");
          setCurriculum(me.curriculum || "");
          setGradeLevel(me.grade_level || "");
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load profile details.");
          setStatus({ type: "error", text: msg });
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [api, toast]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatus(null);
    const finalCurriculum = curriculum.trim();
    const finalGradeLevel = gradeLevel.trim();
    try {
      await api.updateMe({
        display_name: displayName.trim() || null,
        curriculum: finalCurriculum || null,
        grade_level: finalGradeLevel || null,
      });
      await refreshUser();
      setStatus({ type: "success", text: "Profile preferences saved." });
      toast.success("Profile preferences saved.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not save profile updates.");
      setStatus({ type: "error", text: msg });
      toast.error(msg);
    } finally {
      setSaving(false);
    }
  };

  const isStudent = user?.role === "student";
  const isTeacher = user?.role === "teacher";
  const roleLabel = isTeacher ? "Instructor" : isStudent ? "Student" : "Administrator";

  return (
    <div className="app-page app-page-reading space-y-6">
      <div className="app-page-header border-b border-border pb-5">
        <div>
          <p className="app-page-eyebrow">Account identity</p>
          <h1 className="app-page-title text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
            {isTeacher
              ? "Instructor Profile"
              : isStudent
                ? "Student Profile"
                : "Administrator Profile"}
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            {isTeacher
              ? "Manage your account identity and contact details."
              : isStudent
                ? "Personal details and learning preferences used by the AI Tutor."
                : "Manage your administrator account identity and contact details."}
          </p>
        </div>
      </div>

      {status && (
        <div
          role="alert"
          className={`flex items-center gap-2 rounded-xl border px-4 py-3 text-xs font-medium ${
            status.type === "success"
              ? "border-success/30 bg-success/10 text-success"
              : "border-danger/30 bg-danger/10 text-danger"
          }`}
        >
          {status.type === "success" ? (
            <CheckCircle2 className="size-4 shrink-0" />
          ) : (
            <AlertCircle className="size-4 shrink-0" />
          )}
          <span>{status.text}</span>
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading your profile..." />
        </Card>
      ) : (
        <Card className="space-y-6">
          <div className="flex items-center justify-between border-b border-border pb-4">
            <div className="flex items-center gap-2.5">
              <User className="size-4 text-primary" />
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-foreground">
                  {isStudent ? "Learning Profile" : "Account Profile"}
                </h2>
                <p className="mt-1 text-xs text-foreground-muted">
                  {isStudent
                    ? "These details help tailor explanations and study guidance."
                    : "Keep your display name up to date."}
                </p>
              </div>
            </div>
            <Badge variant="neutral">{roleLabel}</Badge>
          </div>

          <form onSubmit={handleSave} className="space-y-4">
            {user?.email && (
              <div className="space-y-1">
                <span className="block text-xs font-semibold text-foreground">Email Address</span>
                <p className="rounded-xl border border-border bg-surface-muted/50 px-3.5 py-2.5 text-sm text-foreground-muted">
                  {user.email}
                </p>
              </div>
            )}

            <Input
              id="profile-display-name"
              label="Display Name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Your preferred name"
              maxLength={120}
            />

            {isStudent && (
              <div className="space-y-3 rounded-xl border border-border bg-surface-muted/30 p-4">
                <div>
                  <h3 className="text-xs font-semibold text-foreground">Study context</h3>
                  <p className="mt-1 text-xs text-foreground-muted">
                    Use the curriculum and level you are currently studying.
                  </p>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <Input
                    id="profile-curriculum"
                    label="Curriculum, Exam Board, or Program"
                    value={curriculum}
                    onChange={(e) => setCurriculum(e.target.value)}
                    placeholder="e.g. KCSE, CBC, IGCSE, BSc Computer Science..."
                    maxLength={120}
                  />

                  <Input
                    id="profile-grade-level"
                    label="Class, Year, Level, or Module"
                    value={gradeLevel}
                    onChange={(e) => setGradeLevel(e.target.value)}
                    placeholder="e.g. Form 4, Grade 8, Year 2, Module 3..."
                    maxLength={120}
                  />
                </div>
              </div>
            )}

            <div className="flex justify-end pt-2">
              <Button type="submit" disabled={saving}>
                {saving ? "Saving..." : "Save Preferences"}
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
};
