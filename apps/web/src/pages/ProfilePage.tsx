import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import { User, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, Button, Input, Badge, Loader } from "../components/ui";

export const ProfilePage: React.FC = () => {
  const { user, api, refreshUser } = useAuth();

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
          setStatus({
            type: "error",
            text: err instanceof Error ? err.message : "Failed to load profile",
          });
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [api]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setStatus(null);
    try {
      await api.updateMe({
        display_name: displayName.trim() || null,
        curriculum: curriculum.trim() || null,
        grade_level: gradeLevel.trim() || null,
      });
      await refreshUser();
      setStatus({ type: "success", text: "Profile preferences saved." });
    } catch (err: unknown) {
      setStatus({
        type: "error",
        text: err instanceof Error ? err.message : "Failed to save profile updates",
      });
    } finally {
      setSaving(false);
    }
  };

  const isTeacher = user?.role === "teacher";

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="border-b border-border pb-5">
        <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
          {isTeacher ? "Instructor Profile" : "Student Profile"}
        </h1>
        <p className="text-xs text-foreground-muted mt-1">
          {isTeacher
            ? "Account identity and curriculum specialization displayed on teacher reviews."
            : "Personal details and curriculum preferences used by the AI Tutor."}
        </p>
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
              <h2 className="text-sm font-semibold text-foreground">Learning Preferences</h2>
            </div>
            <Badge variant="neutral" className="capitalize">
              {user?.role || "student"}
            </Badge>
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
              label="Display Name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Your preferred name"
              maxLength={120}
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">Curriculum</label>
                <select
                  value={curriculum}
                  onChange={(e) => setCurriculum(e.target.value)}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                >
                  <option value="">Select curriculum</option>
                  <option value="KCSE">KCSE (8-4-4)</option>
                  <option value="CBC">CBC Senior School</option>
                  <option value="IGCSE">IGCSE</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">Class / Level</label>
                <select
                  value={gradeLevel}
                  onChange={(e) => setGradeLevel(e.target.value)}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                >
                  <option value="">Select class level</option>
                  <option value="Form 1">Form 1</option>
                  <option value="Form 2">Form 2</option>
                  <option value="Form 3">Form 3</option>
                  <option value="Form 4">Form 4</option>
                  <option value="Grade 10">Grade 10</option>
                  <option value="Grade 11">Grade 11</option>
                  <option value="Grade 12">Grade 12</option>
                </select>
              </div>
            </div>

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
