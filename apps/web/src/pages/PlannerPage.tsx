import React, { useState, useEffect, useRef } from "react";
import { useAuth } from "../context/useAuth";
import { Calendar, Plus, CheckCircle2, Circle, Trash2, AlertCircle } from "lucide-react";
import { Card, Button, Input, EmptyState, Loader, Badge } from "../components/ui";
import { StreamingMarkdown } from "../features/tutor/StreamingMarkdown";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { StudyPlanResponse } from "../api/client";

export const PlannerPage: React.FC = () => {
  const { api, isQuotaExhausted } = useAuth();
  const plannerQuotaReached = isQuotaExhausted("planners");
  const toast = useToast();
  const [plans, setPlans] = useState<StudyPlanResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pendingActions, setPendingActions] = useState<Set<string>>(() => new Set());
  const pendingActionsRef = useRef(new Set<string>());

  const [goal, setGoal] = useState("Prepare for end-of-term Mathematics and Chemistry exams");
  const [examDate, setExamDate] = useState("");
  const [subjectsInput, setSubjectsInput] = useState("Mathematics, Chemistry, Biology");
  const [dailyHours, setDailyHours] = useState("2");
  const [taskFilter, setTaskFilter] = useState<"all" | "today" | "upcoming" | "overdue" | "completed">("all");
  const today = new Date();
  const todayKey = `${today.getFullYear()}-${String(today.getMonth() + 1).padStart(2, "0")}-${String(today.getDate()).padStart(2, "0")}`;
  const allItems = plans.flatMap((plan) => plan.items || []);
  const completedCount = allItems.filter((item) => item.completed).length;
  const todayCount = allItems.filter((item) => item.scheduled_date === todayKey && !item.completed).length;
  const overdueCount = allItems.filter((item) => item.scheduled_date < todayKey && !item.completed).length;

  const loadPlans = async () => {
    try {
      const res = await api.listStudyPlans(20, 0);
      if (res?.plans) {
        setPlans(res.plans);
      }
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load study plans.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    async function init() {
      try {
        const res = await api.listStudyPlans(20, 0);
        if (!ignore && res?.plans) {
          setPlans(res.plans);
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load study plans.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    init();
    return () => {
      ignore = true;
    };
  }, [api, toast]);

  const handleGeneratePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal.trim() || plannerQuotaReached) return;

    setGenerating(true);
    setError(null);
    try {
      const subjects = subjectsInput
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);

      await api.generateStudyPlan({
        goal: goal.trim(),
        exam_date: examDate || null,
        subjects,
        daily_hours: Math.min(12, Math.max(0.5, Number(dailyHours) || 2)),
      });
      toast.success("Study plan created.");
      await loadPlans();
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not generate study plan right now.");
      setError(msg);
      toast.error(msg);
    } finally {
      setGenerating(false);
    }
  };

  const handleToggle = async (planId: string, itemId: string, currentCompleted: boolean) => {
    const actionKey = `item:${itemId}`;
    if (pendingActionsRef.current.has(actionKey)) return;
    pendingActionsRef.current.add(actionKey);
    setPendingActions((previous) => new Set(previous).add(actionKey));
    setError(null);
    try {
      const updatedItem = await api.toggleStudyPlanItem(itemId, !currentCompleted);
      setPlans((prev) =>
        prev.map((p) => {
          if (p.id !== planId) return p;
          return {
            ...p,
            items: p.items.map((it) =>
              it.id === itemId ? { ...it, completed: updatedItem.completed } : it,
            ),
          };
        }),
      );
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update study task.");
      setError(msg);
      toast.error(msg);
    } finally {
      pendingActionsRef.current.delete(actionKey);
      setPendingActions((previous) => {
        const next = new Set(previous);
        next.delete(actionKey);
        return next;
      });
    }
  };

  const handleDeletePlan = async (planId: string) => {
    if (!window.confirm("Delete this study plan and its tasks? This cannot be undone.")) return;
    const actionKey = `plan:${planId}`;
    if (pendingActionsRef.current.has(actionKey)) return;
    pendingActionsRef.current.add(actionKey);
    setPendingActions((previous) => new Set(previous).add(actionKey));
    setError(null);
    try {
      await api.deleteStudyPlan(planId);
      setPlans((prev) => prev.filter((p) => p.id !== planId));
      toast.success("Study plan deleted.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not delete study plan.");
      setError(msg);
      toast.error(msg);
    } finally {
      pendingActionsRef.current.delete(actionKey);
      setPendingActions((previous) => {
        const next = new Set(previous);
        next.delete(actionKey);
        return next;
      });
    }
  };

  return (
    <div className="app-page space-y-6 sm:space-y-8">
      <div className="app-page-header">
        <div>
          <p className="app-page-eyebrow">Plan with purpose</p>
          <h1 className="app-page-title text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
          AI Revision Study Planner
        </h1>
        <p className="app-page-description text-xs text-foreground-muted mt-0.5">
            Generate structured daily study schedules tailored to your subjects and exam dates.
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {plannerQuotaReached && (
        <div
          role="alert"
          className="rounded-xl border border-warning/30 bg-warning/10 p-3.5 text-xs text-foreground"
        >
          You have used all your study-plan generations for today. Your planner quota resets at
          midnight EAT.
        </div>
      )}

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: "Total sessions", value: allItems.length },
          { label: "Completed", value: completedCount },
          { label: "Due today", value: todayCount },
          { label: "Overdue", value: overdueCount },
        ].map((stat) => (
          <Card key={stat.label} className="p-3 sm:p-4">
            <p className="text-xs text-foreground-muted">{stat.label}</p>
            <p className="mt-1 text-xl font-bold text-foreground tabular-nums">{stat.value}</p>
          </Card>
        ))}
      </section>

      {/* Plan Generator Form */}
      <Card>
        <form onSubmit={handleGeneratePlan} className="space-y-4">
          <h2 className="text-sm font-semibold text-foreground">Create a Revision Schedule</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <Input
              label="Study Goal"
              required
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="e.g. KCSE Term 3 Mock Revision"
              disabled={generating || plannerQuotaReached}
            />
            <Input
              label="Subjects (comma-separated)"
              value={subjectsInput}
              onChange={(e) => setSubjectsInput(e.target.value)}
              placeholder="Mathematics, Chemistry, Physics"
              disabled={generating || plannerQuotaReached}
            />
            <Input
              label="Target Exam Date (optional)"
              type="date"
              value={examDate}
              onChange={(e) => setExamDate(e.target.value)}
              disabled={generating || plannerQuotaReached}
            />
            <Input
              label="Daily Study Hours"
              type="number"
              min="0.5"
              max="12"
              step="0.5"
              value={dailyHours}
              onChange={(e) => setDailyHours(e.target.value)}
              disabled={generating || plannerQuotaReached}
            />
          </div>
          <div className="flex justify-end">
            <Button type="submit" disabled={generating || plannerQuotaReached || !goal.trim()}>
              <Plus className="size-4" />
              <span>{generating ? "Generating Schedule..." : "Generate Study Plan"}</span>
            </Button>
          </div>
        </form>
      </Card>

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading your study plans..." />
        </Card>
      ) : plans.length === 0 ? (
        <EmptyState
          icon={<Calendar className="size-6" />}
          title="No active revision schedule"
          description="Set your study goal and subjects above to generate a daily study agenda."
        />
      ) : (
        <div className="space-y-4">
          <div className="flex flex-wrap gap-2" role="group" aria-label="Filter study tasks">
            {([
              ["all", "All tasks"],
              ["today", "Today"],
              ["upcoming", "Upcoming"],
              ["overdue", "Overdue"],
              ["completed", "Completed"],
            ] as const).map(([value, label]) => (
              <button
                key={value}
                type="button"
                onClick={() => setTaskFilter(value)}
                aria-pressed={taskFilter === value}
                className={`min-h-11 rounded-full border px-4 text-xs font-semibold transition-colors ${
                  taskFilter === value
                    ? "border-primary bg-primary/10 text-primary"
                    : "border-border bg-surface text-foreground-muted hover:border-primary/40"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {plans.map((p) => {
            const doneCount = (p.items || []).filter((i) => i.completed).length;
            const totalCount = (p.items || []).length;
            const visibleItems = (p.items || []).filter((item) => {
              if (taskFilter === "today") return item.scheduled_date === todayKey && !item.completed;
              if (taskFilter === "upcoming") return item.scheduled_date > todayKey && !item.completed;
              if (taskFilter === "overdue") return item.scheduled_date < todayKey && !item.completed;
              if (taskFilter === "completed") return item.completed;
              return true;
            });

            return (
              <Card key={p.id} className="p-5 sm:p-6 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
                  <div>
                    <h3 className="text-base font-semibold text-foreground">{p.goal}</h3>
                    <p className="text-xs text-foreground-muted mt-0.5">
                      {p.exam_date ? `Target date: ${p.exam_date} • ` : ""}
                      {doneCount} of {totalCount} tasks completed
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={doneCount === totalCount && totalCount > 0 ? "success" : "info"}
                    >
                      {totalCount > 0 ? `${Math.round((doneCount / totalCount) * 100)}%` : "0%"}
                    </Badge>
                    <button
                      type="button"
                      onClick={() => handleDeletePlan(p.id)}
                      disabled={pendingActions.has(`plan:${p.id}`)}
                      aria-label={`Delete plan ${p.goal}`}
                      className="flex min-h-11 min-w-11 items-center justify-center rounded-lg text-foreground-muted transition-colors hover:bg-danger/10 hover:text-danger"
                    >
                      <Trash2 className="size-4" />
                    </button>
                  </div>
                </div>

                <div className="grid gap-2">
                  {visibleItems.length ? visibleItems.map((it) => (
                    <button
                      key={it.id}
                      type="button"
                      onClick={() => handleToggle(p.id, it.id, it.completed)}
                      disabled={
                        pendingActions.has(`item:${it.id}`) || pendingActions.has(`plan:${p.id}`)
                      }
                      aria-pressed={it.completed}
                      aria-busy={pendingActions.has(`item:${it.id}`)}
                      className={`w-full text-left flex items-center gap-3 p-3.5 rounded-xl border transition-all cursor-pointer ${
                        it.completed
                          ? "bg-success/8 border-success/30 text-foreground"
                          : "bg-surface-muted/50 border-border hover:bg-surface-muted text-foreground"
                      }`}
                    >
                      {it.completed ? (
                        <CheckCircle2 className="size-5 text-success shrink-0" />
                      ) : (
                        <Circle className="size-5 text-foreground-muted shrink-0" />
                      )}
                      <div className="flex-1 min-w-0 text-sm">
                        <div className="flex flex-wrap items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-foreground-muted">
                          <span>{it.scheduled_date}</span>
                          <span>•</span>
                          <span>{it.subject}</span>
                          <span>•</span>
                          <span>{it.duration_minutes} mins</span>
                        </div>
                        <div
                          className={
                            it.completed ? "line-through opacity-70 mt-0.5" : "font-medium mt-0.5"
                          }
                        >
                          <StreamingMarkdown content={it.topic} contentKind="planner" className="text-sm [&_p]:mb-0" />
                        </div>
                      </div>
                    </button>
                  )) : (
                    <p className="rounded-xl bg-surface-muted px-4 py-5 text-center text-xs text-foreground-muted">
                      No {taskFilter === "all" ? "" : taskFilter + " "}tasks in this plan.
                    </p>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
};
