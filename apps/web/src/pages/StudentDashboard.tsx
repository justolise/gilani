import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  MessageSquare,
  BookOpen,
  FileText,
  Calendar,
  ArrowRight,
  Sparkles,
  Clock,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import type { RateLimitStatusResponse, StudyPlanResponse } from "../api/client";
import { Card, Button, Badge, Loader } from "../components/ui";

export const StudentDashboard: React.FC = () => {
  const { user, api } = useAuth();
  const [recentThreads, setRecentThreads] = useState<
    { id: string; title: string; subject?: string | null; updated_at?: string | null }[]
  >([]);
  const [activePlan, setActivePlan] = useState<StudyPlanResponse | null>(null);
  const [quizCount, setQuizCount] = useState<number>(0);
  const [rateLimit, setRateLimit] = useState<RateLimitStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function loadData() {
      try {
        const [threadsRes, plansRes, quizzesRes, quotaRes] = await Promise.allSettled([
          api.listThreads(),
          api.listStudyPlans(5, 0),
          api.listQuizzes(5, 0),
          api.getRateLimitStatus(),
        ]);

        if (ignore) return;

        if (threadsRes.status === "fulfilled" && threadsRes.value) {
          setRecentThreads(
            (threadsRes.value.threads || []).slice(0, 3).map((t) => ({
              id: t.id,
              title: t.title || "Study Session",
              subject: t.subject,
              updated_at: t.updated_at,
            })),
          );
        }

        if (plansRes.status === "fulfilled" && plansRes.value?.plans?.length) {
          setActivePlan(plansRes.value.plans[0]);
        }

        if (quizzesRes.status === "fulfilled" && quizzesRes.value) {
          setQuizCount(quizzesRes.value.total || quizzesRes.value.quizzes?.length || 0);
        }

        if (quotaRes.status === "fulfilled" && quotaRes.value) {
          setRateLimit(quotaRes.value);
        }

        if (
          threadsRes.status === "rejected" &&
          plansRes.status === "rejected" &&
          quizzesRes.status === "rejected"
        ) {
          setError("Unable to load your learning overview right now.");
        }
      } catch {
        if (!ignore) setError("Unable to load your learning overview right now.");
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadData();
    return () => {
      ignore = true;
    };
  }, [api]);

  const nextTask = activePlan?.items?.find((item) => !item.completed) ?? null;
  const completedTasks = activePlan?.items?.filter((item) => item.completed).length ?? 0;
  const totalTasks = activePlan?.items?.length ?? 0;

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      {/* ─── A. Welcome & Learning Context ─────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            Welcome back{user?.display_name ? `, ${user.display_name}` : ""}
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            {user?.curriculum || user?.grade_level
              ? [user.curriculum, user.grade_level].filter(Boolean).join(" • ")
              : "Secondary School Study Workspace"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {user?.curriculum && <Badge variant="info">{user.curriculum}</Badge>}
          {user?.grade_level && <Badge variant="neutral">{user.grade_level}</Badge>}
          {rateLimit && (
            <Badge variant="success">
              {rateLimit.daily_messages_remaining}/{rateLimit.daily_messages_limit} messages left
              today
            </Badge>
          )}
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* ─── C. Prominent AI Tutor Entry ───────────────────────────── */}
      <div className="rounded-3xl bg-surface border border-primary/25 p-6 sm:p-8 shadow-xs">
        <div className="max-w-xl space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5" />
            <span>AI Curriculum Tutor</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-serif font-bold text-foreground leading-snug">
            Ready to tackle difficult concepts or review past questions?
          </h2>
          <p className="text-xs sm:text-sm text-foreground-muted leading-relaxed">
            Ask any question across Mathematics, Sciences, Languages, or Humanities. Step-by-step
            Socratic explanations with mathematical notation and diagrams.
          </p>
          <div className="pt-2 flex flex-wrap gap-3">
            <Link to="/app/chat">
              <Button variant="primary" size="lg" className="flex items-center gap-2 font-semibold">
                <span>Start Learning Session</span>
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
            <Link to="/app/notes">
              <Button variant="outline" size="lg">
                Upload Study Notes
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {/* ─── B & D. Learning Overview & Continue Studying ──────────── */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Continue Studying Card */}
        <Card className="md:col-span-2 space-y-4">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-primary" />
              <h3 className="text-sm font-semibold text-foreground">Continue Studying</h3>
            </div>
            <Link to="/app/chat" className="text-xs text-primary hover:underline font-medium">
              Open Tutor
            </Link>
          </div>

          {loading ? (
            <div className="py-8">
              <Loader size="sm" text="Loading your recent sessions..." />
            </div>
          ) : recentThreads.length > 0 ? (
            <div className="space-y-2">
              {recentThreads.map((thread) => (
                <Link
                  key={thread.id}
                  to={`/app/chat/${thread.id}`}
                  className="flex items-center justify-between p-3 rounded-xl bg-surface-muted/50 hover:bg-surface-muted transition-colors border border-border/60 group"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <MessageSquare className="w-4 h-4 text-foreground-muted group-hover:text-primary transition-colors shrink-0" />
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-foreground truncate">{thread.title}</p>
                      {thread.subject && (
                        <p className="text-[11px] text-foreground-muted truncate">
                          {thread.subject}
                        </p>
                      )}
                    </div>
                  </div>
                  <ArrowRight className="w-3.5 h-3.5 text-foreground-muted group-hover:text-foreground shrink-0 ml-2" />
                </Link>
              ))}
            </div>
          ) : (
            <div className="py-6 text-center space-y-2">
              <p className="text-xs text-foreground-muted">
                No previous tutoring sessions yet. Start a conversation to build your history.
              </p>
              <Link to="/app/chat" className="inline-block">
                <Button variant="outline" size="sm">
                  Start your first session
                </Button>
              </Link>
            </div>
          )}
        </Card>

        {/* Study Tools & Real Activity Overview */}
        <div className="space-y-4">
          <Card className="space-y-3">
            <h3 className="text-xs font-semibold text-foreground-muted uppercase tracking-wider">
              Study Tools
            </h3>
            <div className="space-y-1.5">
              <Link
                to="/app/notes"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <FileText className="w-4 h-4 text-primary" />
                  <span>My Notes</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>

              <Link
                to="/app/quizzes"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <BookOpen className="w-4 h-4 text-primary" />
                  <span>Quizzes{quizCount > 0 ? ` (${quizCount})` : ""}</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>

              <Link
                to="/app/planner"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <Calendar className="w-4 h-4 text-primary" />
                  <span>
                    Study Planner
                    {totalTasks > 0 ? ` (${completedTasks}/${totalTasks})` : ""}
                  </span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>
            </div>
          </Card>

          {/* E. Next Action from Real Data */}
          <Card className="bg-surface-muted/40 space-y-2 p-4">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <CheckCircle2 className="w-4 h-4 text-success" />
              <span>{nextTask ? "Next Planned Study Task" : "Suggested Next Step"}</span>
            </div>
            {nextTask ? (
              <>
                <p className="text-xs text-foreground font-medium">
                  {nextTask.subject}: {nextTask.topic}
                </p>
                <p className="text-[11px] text-foreground-muted">
                  Scheduled for {nextTask.scheduled_date} • {nextTask.duration_minutes} mins
                </p>
                <Link to="/app/planner" className="inline-block pt-1">
                  <span className="text-xs font-semibold text-primary hover:underline">
                    View study planner &rarr;
                  </span>
                </Link>
              </>
            ) : (
              <>
                <p className="text-xs text-foreground-muted">
                  Generate a personalized revision plan or practice quiz to organize your upcoming
                  study goals.
                </p>
                <Link to="/app/planner" className="inline-block pt-1">
                  <span className="text-xs font-semibold text-primary hover:underline">
                    Create a study plan &rarr;
                  </span>
                </Link>
              </>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
