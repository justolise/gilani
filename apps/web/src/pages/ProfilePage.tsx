import React, { useEffect, useState } from "react";
import { useAuth } from "../context/useAuth";
import { User, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, Button, Input, Badge, Loader } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import { ALL_PRESET_CURRICULA, EDUCATION_LEVELS, inferLevelFromCurriculum } from "../lib/education";

const ALL_PRESET_CLASSES = Array.from(
  new Set(EDUCATION_LEVELS.flatMap((lvl) => lvl.classSuggestions)),
);

const isPresetCurriculum = (val: string) => !val || ALL_PRESET_CURRICULA.some((c) => c.id === val);

const isPresetClass = (val: string) => !val || ALL_PRESET_CLASSES.includes(val);

export const ProfilePage: React.FC = () => {
  const { user, api, refreshUser } = useAuth();
  const toast = useToast();

  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [levelId, setLevelId] = useState<string>(() => inferLevelFromCurriculum(user?.curriculum, user?.grade_level));
  const [curriculum, setCurriculum] = useState(user?.curriculum || "");
  const [customCurriculum, setCustomCurriculum] = useState("");
  const [gradeLevel, setGradeLevel] = useState(user?.grade_level || "");
  const [customGradeLevel, setCustomGradeLevel] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const selectedLevel = EDUCATION_LEVELS.find((l) => l.id === levelId) ?? EDUCATION_LEVELS[2];

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const me = await api.getMe();
        if (!ignore && me) {
          setDisplayName(me.display_name || "");
          const loadedCurr = me.curriculum || "";
          const loadedGrade = me.grade_level || "";
          setLevelId(inferLevelFromCurriculum(loadedCurr, loadedGrade));
          if (isPresetCurriculum(loadedCurr)) {
            setCurriculum(loadedCurr);
            setCustomCurriculum("");
          } else {
            setCurriculum("__custom__");
            setCustomCurriculum(loadedCurr);
          }
          if (isPresetClass(loadedGrade)) {
            setGradeLevel(loadedGrade);
            setCustomGradeLevel("");
          } else {
            setGradeLevel("__custom__");
            setCustomGradeLevel(loadedGrade);
          }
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
    const finalCurriculum =
      curriculum === "__custom__" ? customCurriculum.trim() : curriculum.trim();
    const finalGradeLevel =
      gradeLevel === "__custom__" ? customGradeLevel.trim() : gradeLevel.trim();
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

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div className="border-b border-border pb-5">
        <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
          {isTeacher ? "Instructor Profile" : isStudent ? "Student Profile" : "Administrator Profile"}
        </h1>
        <p className="text-xs text-foreground-muted mt-1">
          {isTeacher
            ? "Manage your account identity and contact details."
            : isStudent
              ? "Personal details and learning preferences used by the AI Tutor."
              : "Manage your administrator account identity and contact details."}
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
              <h2 className="text-sm font-semibold text-foreground">{isStudent ? "Learning Preferences" : "Account Information"}</h2>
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

            {isStudent && (
              <>
            <div className="space-y-1.5">
              <label
                htmlFor="profile-level"
                className="block text-xs font-semibold text-foreground"
              >
                Education Level
              </label>
              <select
                id="profile-level"
                value={levelId}
                onChange={(e) => {
                  const nextId = e.target.value;
                  setLevelId(nextId);
                  const nextLvl = EDUCATION_LEVELS.find((l) => l.id === nextId);
                  if (nextLvl && nextLvl.curricula.length > 0) {
                    setCurriculum(nextLvl.curricula[0].id);
                    setCustomCurriculum("");
                  }
                }}
                className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
              >
                {EDUCATION_LEVELS.map((lvl) => (
                  <option key={lvl.id} value={lvl.id}>
                    {lvl.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div className="space-y-2">
                <label
                  htmlFor="profile-curriculum"
                  className="block text-xs font-semibold text-foreground"
                >
                  Curriculum / Program
                </label>
                <select
                  id="profile-curriculum"
                  value={curriculum}
                  onChange={(e) => setCurriculum(e.target.value)}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                >
                  <option value="">Select curriculum or program</option>
                  {EDUCATION_LEVELS.map((lvl) => (
                    <optgroup key={lvl.id} label={lvl.label}>
                      {lvl.curricula.map((c) => (
                        <option key={`${lvl.id}-${c.id}`} value={c.id}>
                          {c.label} — {c.desc}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                  <option value="__custom__">Other / Custom…</option>
                </select>
                {curriculum === "__custom__" && (
                  <Input
                    value={customCurriculum}
                    onChange={(e) => setCustomCurriculum(e.target.value)}
                    placeholder="e.g. BSc Computer Science, KASNEB CPA..."
                    maxLength={120}
                  />
                )}
              </div>

              <div className="space-y-2">
                <label
                  htmlFor="profile-grade-level"
                  className="block text-xs font-semibold text-foreground"
                >
                  Class / Year / Level
                </label>
                <select
                  id="profile-grade-level"
                  value={gradeLevel}
                  onChange={(e) => setGradeLevel(e.target.value)}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                >
                  <option value="">Select class, year, or level</option>
                  {EDUCATION_LEVELS.map((lvl) => (
                    <optgroup key={lvl.id} label={lvl.label}>
                      {lvl.classSuggestions.map((cls) => (
                        <option key={`${lvl.id}-${cls}`} value={cls}>
                          {cls}
                        </option>
                      ))}
                    </optgroup>
                  ))}
                  <option value="__custom__">Other / Custom…</option>
                </select>
                {gradeLevel === "__custom__" && (
                  <Input
                    value={customGradeLevel}
                    onChange={(e) => setCustomGradeLevel(e.target.value)}
                    placeholder={selectedLevel.classPlaceholder}
                    maxLength={120}
                  />
                )}
              </div>
            </div>

              </>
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
