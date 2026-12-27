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
  AlertCircle,
  Target,
  TrendingUp,
  Repeat,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import { StreamingMarkdown } from "../features/tutor/StreamingMarkdown";
import type {
  QuizProgressResponse,
  RateLimitStatusResponse,
  StudyPlanResponse,
  RevisionScheduleResponse,
} from "../api/client";
import { Card, Button, Badge, Loader } from "../components/ui";

export const StudentDashboard: React.FC = () => {
  const { user, api } = useAuth();
  const [recentThreads, setRecentThreads] = useState<
    { id: string; title: string; subject?: string | null; updated_at?: string | null }[]
  >([]);
  const [activePlan, setActivePlan] = useState<StudyPlanResponse | null>(null);
  const [quizCount, setQuizCount] = useState(0);
  const [quizProgress, setQuizProgress] = useState<QuizProgressResponse | null>(null);
  const [revisionSchedule, setRevisionSchedule] = useState<RevisionScheduleResponse | null>(null);
  const [rateLimit, setRateLimit] = useState<RateLimitStatusResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function loadData() {
      try {
        const [threadsRes, plansRes, quizzesRes, quotaRes, progressRes, revisionRes] =
          await Promise.allSettled([
            api.listThreads(),
            api.listStudyPlans(5, 0),
            api.listQuizzes(5, 0),
            api.getRateLimitStatus(),
            api.getQuizProgress(),
            api.getRevisionSchedule(),
          ]);
        if (ignore) return;

        if (threadsRes.status === "fulfilled" && threadsRes.value) {
          setRecentThreads(
            (threadsRes.value.threads || []).slice(0, 2).map((thread) => ({
              id: thread.id,
              title: thread.title || "Study Session",
              subject: thread.subject,
              updated_at: thread.updated_at,
            })),
          );
        }
        if (plansRes.status === "fulfilled" && plansRes.value?.plans?.length) {
          setActivePlan(plansRes.value.plans[0]);
        }
        if (quizzesRes.status === "fulfilled" && quizzesRes.value) {
          setQuizCount(quizzesRes.value.total || quizzesRes.value.quizzes?.length || 0);
        }
        if (quotaRes.status === "fulfilled" && quotaRes.value) setRateLimit(quotaRes.value);
        if (progressRes.status === "fulfilled" && progressRes.value)
          setQuizProgress(progressRes.value);
        if (revisionRes.status === "fulfilled" && revisionRes.value)
          setRevisionSchedule(revisionRes.value);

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
    void loadData();
    return () => {
      ignore = true;
    };
  }, [api]);

  const completedTasks = activePlan?.items?.filter((item) => item.completed).length ?? 0;
  const totalTasks = activePlan?.items?.length ?? 0;
  const now = new Date();
  const todayKey = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
  const todayTasks = activePlan?.items?.filter((item) => item.scheduled_date === todayKey) ?? [];
  const pendingTodayTasks = todayTasks.filter((item) => !item.completed);

  const tools = [
    {
      title: "My Notes",
      description: "Study from your own documents.",
      to: "/app/notes",
      icon: FileText,
    },
    {
      title: "Quizzes",
      description: quizCount
        ? `${quizCount} saved quizzes`
        : "Practise and check your understanding.",
      to: "/app/quizzes",
      icon: BookOpen,
    },
    {
      title: "Study Planner",
      description: totalTasks
        ? `${completedTasks} of ${totalTasks} tasks completed`
        : "Organise your revision.",
      to: "/app/planner",
      icon: Calendar,
    },
  ];

  return (
    <div className="app-page space-y-6 sm:space-y-8">
      <div className="app-page-header flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="app-page-eyebrow">Your learning space</p>
          <h1 className="app-page-title font-serif text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Welcome back{user?.display_name ? `, ${user.display_name}` : ""}
          </h1>
          <p className="app-page-description mt-1 text-sm text-foreground-muted">
            What would you like to work on today?
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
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

      <section className="rounded-2xl border border-primary/25 bg-surface p-5 sm:p-7">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="max-w-xl space-y-2">
            <span className="inline-flex items-center gap-2 rounded-full bg-primary/10 px-3 py-1 text-xs font-semibold text-primary">
              <Sparkles className="h-3.5 w-3.5" /> AI Curriculum Tutor
            </span>
            <h2 className="font-serif text-xl sm:text-2xl font-bold leading-snug text-foreground">
              Learn something new today.
            </h2>
            <p className="text-sm leading-relaxed text-foreground-muted">
              Ask a question and get a clear, step-by-step explanation shaped around your learning
              context.
            </p>
          </div>
          <Link to="/app/chat" className="shrink-0">
            <Button
              variant="primary"
              size="lg"
              className="flex w-full items-center justify-center gap-2 font-semibold sm:w-auto"
            >
              Start learning <ArrowRight className="h-4 w-4" />
            </Button>
          </Link>
        </div>
      </section>

      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Your study tools</h2>
            <p className="text-xs text-foreground-muted">Open a tool when you need it.</p>
          </div>
          {totalTasks > 0 && (
            <span className="text-xs text-foreground-muted">
              {completedTasks}/{totalTasks} planner tasks done
            </span>
          )}
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          {tools.map((tool) => {
            const Icon = tool.icon;
            return (
              <Link
                key={tool.to}
                to={tool.to}
                className="group rounded-2xl border border-border bg-surface p-4 transition-colors hover:border-primary/40"
              >
                <div className="flex items-center justify-between">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Icon className="h-4 w-4" />
                  </span>
                  <ArrowRight className="h-4 w-4 text-foreground-muted transition-transform group-hover:translate-x-0.5" />
                </div>
                <h3 className="mt-3 text-sm font-semibold text-foreground">{tool.title}</h3>
                <p className="mt-1 text-xs text-foreground-muted">{tool.description}</p>
              </Link>
            );
          })}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
            <div>
              <h2 className="text-sm font-semibold text-foreground">Today's study</h2>
              <p className="text-xs text-foreground-muted">
                {pendingTodayTasks.length} of {todayTasks.length} scheduled sessions remaining
              </p>
            </div>
            <Link to="/app/planner" className="text-xs font-semibold text-primary hover:underline">
              Open planner
            </Link>
          </div>
          {loading ? (
            <div className="py-3">
              <Loader size="sm" text="Loading today's tasks..." />
            </div>
          ) : todayTasks.length ? (
            <div className="space-y-2">
              {todayTasks.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center gap-3 rounded-xl bg-surface-muted px-3 py-2.5"
                >
                  <span className={item.completed ? "text-success" : "text-primary"}>
                    {item.completed ? "✓" : "○"}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p
                      className={
                        item.completed
                          ? "truncate text-xs text-foreground-muted line-through"
                          : "truncate text-xs font-semibold text-foreground"
                      }
                    >
                      {item.subject}: {item.topic}
                    </p>
                    <p className="mt-0.5 text-[11px] text-foreground-muted">
                      {item.duration_minutes} minutes
                    </p>
                  </div>
                  <Badge variant={item.completed ? "success" : "info"}>
                    {item.completed ? "Done" : "To do"}
                  </Badge>
                </div>
              ))}
            </div>
          ) : (
            <div className="py-4 text-center">
              <p className="text-xs text-foreground-muted">
                No sessions scheduled for today in your current plan.
              </p>
              <Link
                to="/app/planner"
                className="mt-2 inline-flex text-xs font-semibold text-primary hover:underline"
              >
                Plan a study session
              </Link>
            </div>
          )}
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between gap-3 border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Repeat className="h-4 w-4 text-primary" />
              <div>
                <h2 className="text-sm font-semibold text-foreground">Revision schedule</h2>
                <p className="text-xs text-foreground-muted">
                  Topics are scheduled from your quiz results.
                </p>
              </div>
            </div>
            <Badge variant={revisionSchedule?.due_count ? "warning" : "success"}>
              {revisionSchedule?.due_count ?? 0} due
            </Badge>
          </div>
          {revisionSchedule?.items.length ? (
            <div className="space-y-2">
              {revisionSchedule.items.slice(0, 4).map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-3 rounded-xl bg-surface-muted px-3 py-2.5"
                >
                  <div className="min-w-0">
                    <StreamingMarkdown
                      content={item.topic}
                      disableLinks
                      className="text-xs font-semibold [&_p]:mb-0 [&_p]:truncate"
                    />
                    <p className="text-[11px] text-foreground-muted">
                      {item.last_accuracy}% last accuracy · {item.interval_days}-day interval
                    </p>
                  </div>
                  <span
                    className={
                      item.is_due
                        ? "shrink-0 text-[11px] font-semibold text-warning"
                        : "shrink-0 text-[11px] text-foreground-muted"
                    }
                  >
                    {item.is_due ? "Due now" : new Date(item.next_review_at).toLocaleDateString()}
                  </span>
                </div>
              ))}
            </div>
          ) : (
            <p className="py-2 text-xs text-foreground-muted">
              Complete a practice quiz to start building your revision schedule.
            </p>
          )}
          <Link
            to="/app/quizzes"
            className="inline-flex text-xs font-semibold text-primary hover:underline"
          >
            Practise a scheduled topic
          </Link>
        </Card>
      </div>

      <Card className="space-y-4">
        <div className="flex items-center justify-between gap-3 border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <Target className="h-4 w-4 text-primary" />
            <div>
              <h2 className="text-sm font-semibold text-foreground">Learning progress</h2>
              <p className="text-xs text-foreground-muted">
                Based on your 500 most recent quiz attempts.
              </p>
            </div>
          </div>
          <Link to="/app/quizzes" className="text-xs font-medium text-primary hover:underline">
            Practise more
          </Link>
        </div>
        {loading ? (
          <div className="py-4">
            <Loader size="sm" text="Calculating your progress..." />
          </div>
        ) : !quizProgress || quizProgress.attempts_count === 0 ? (
          <div className="py-3 text-center">
            <p className="text-sm font-medium text-foreground">
              Your progress starts with practice.
            </p>
            <p className="mt-1 text-xs text-foreground-muted">
              Complete a quiz to see your scores and topics to revise.
            </p>
            <Link
              to="/app/quizzes"
              className="mt-2 inline-flex text-xs font-semibold text-primary hover:underline"
            >
              Create your first quiz
            </Link>
          </div>
        ) : (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <div className="rounded-xl bg-surface-muted p-3">
                <p className="text-[11px] text-foreground-muted">Average score</p>
                <p className="mt-1 text-xl font-bold text-foreground">
                  {quizProgress.average_score ?? 0}%
                </p>
              </div>
              <div className="rounded-xl bg-surface-muted p-3">
                <p className="text-[11px] text-foreground-muted">Latest score</p>
                <p className="mt-1 text-xl font-bold text-foreground">
                  {quizProgress.latest_score ?? 0}%
                </p>
              </div>
              <div className="rounded-xl bg-surface-muted p-3">
                <p className="text-[11px] text-foreground-muted">Quiz attempts</p>
                <p className="mt-1 text-xl font-bold text-foreground">
                  {quizProgress.attempts_count}
                </p>
              </div>
              <div className="rounded-xl bg-surface-muted p-3">
                <p className="text-[11px] text-foreground-muted">Questions answered</p>
                <p className="mt-1 text-xl font-bold text-foreground">
                  {quizProgress.questions_answered}
                </p>
              </div>
            </div>
            <div className="space-y-3">
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-primary" />
                <h3 className="text-xs font-semibold text-foreground">Topics to review</h3>
              </div>
              {quizProgress.topic_performance.filter((topic) => topic.needs_review).length ? (
                <div className="space-y-3">
                  {quizProgress.topic_performance
                    .filter((topic) => topic.needs_review)
                    .slice(0, 5)
                    .map((topic) => (
                      <div key={topic.topic} className="space-y-1">
                        <div className="flex items-center justify-between gap-3 text-xs">
                          <StreamingMarkdown
                            content={topic.topic}
                            disableLinks
                            className="text-xs font-medium [&_p]:mb-0"
                          />
                          <span className="text-foreground-muted">
                            {topic.accuracy}% accuracy · {topic.questions_answered} questions
                          </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                          <div
                            className="h-full rounded-full bg-warning"
                            style={{ width: `${topic.accuracy}%` }}
                          />
                        </div>
                      </div>
                    ))}
                </div>
              ) : (
                <p className="text-xs text-foreground-muted">
                  No repeated difficulty detected yet. Keep practising to build a clearer picture.
                </p>
              )}
            </div>
          </>
        )}
      </Card>

      <Card className="space-y-3">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <div className="flex items-center gap-2">
            <Clock className="h-4 w-4 text-primary" />
            <h2 className="text-sm font-semibold text-foreground">Continue studying</h2>
          </div>
          <Link to="/app/chat" className="text-xs font-medium text-primary hover:underline">
            All sessions
          </Link>
        </div>
        {loading ? (
          <div className="py-5">
            <Loader size="sm" text="Loading recent sessions..." />
          </div>
        ) : recentThreads.length ? (
          <div className="divide-y divide-border">
            {recentThreads.map((thread) => (
              <Link
                key={thread.id}
                to={`/app/chat/${thread.id}`}
                className="flex items-center justify-between gap-3 py-3 first:pt-1 last:pb-1 group"
              >
                <div className="flex min-w-0 items-center gap-3">
                  <MessageSquare className="h-4 w-4 shrink-0 text-foreground-muted group-hover:text-primary" />
                  <div className="min-w-0">
                    <StreamingMarkdown
                      content={thread.title}
                      disableLinks
                      className="text-xs font-medium [&_p]:mb-0 [&_p]:truncate"
                    />
                    {thread.subject && (
                      <p className="truncate text-[11px] text-foreground-muted">{thread.subject}</p>
                    )}
                  </div>
                </div>
                <ArrowRight className="h-4 w-4 shrink-0 text-foreground-muted" />
              </Link>
            ))}
          </div>
        ) : (
          <div className="py-4 text-center">
            <p className="text-xs text-foreground-muted">
              Your recent tutoring sessions will appear here.
            </p>
            <Link
              to="/app/chat"
              className="mt-2 inline-flex text-xs font-semibold text-primary hover:underline"
            >
              Start your first session
            </Link>
          </div>
        )}
      </Card>
    </div>
  );
};
