import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  GraduationCap,
  Clock,
  CheckCircle2,
  AlertCircle,
  Bell,
  ArrowRight,
  User,
} from "lucide-react";
import { Card, Badge, Button, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import type {
  TeacherAssignmentItem,
  TeacherEscalationItem,
  TeacherLearnerProgressResponse,
} from "../api/client";

export const TeacherDashboard: React.FC = () => {
  const { user, api } = useAuth();
  const [escalations, setEscalations] = useState<TeacherEscalationItem[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [learners, setLearners] = useState<TeacherAssignmentItem[]>([]);
  const [progressByStudent, setProgressByStudent] = useState<
    Record<string, TeacherLearnerProgressResponse>
  >({});
  const [expandedStudentId, setExpandedStudentId] = useState<string | null>(null);
  const [progressLoadingId, setProgressLoadingId] = useState<string | null>(null);
  const [progressError, setProgressError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function loadWorkspace() {
      try {
        const [escRes, notifRes] = await Promise.allSettled([
          api.listTeacherEscalations({ limit: 50 }),
          api.listNotifications(),
        ]);

        if (!ignore) {
          if (escRes.status === "fulfilled" && Array.isArray(escRes.value)) {
            setEscalations(escRes.value);
          } else if (escRes.status === "rejected") {
            setError("Unable to load the escalation queue right now.");
          }

          if (notifRes.status === "fulfilled" && notifRes.value) {
            setUnreadNotifications(notifRes.value.unread_count || 0);
          }
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadWorkspace();
    return () => {
      ignore = true;
    };
  }, [api]);

  useEffect(() => {
    let ignore = false;
    api
      .listTeacherLearners({ limit: 20 })
      .then((result) => {
        if (!ignore) setLearners(result.items);
      })
      .catch(() => {
        if (!ignore) setProgressError("Unable to load assigned learners right now.");
      });
    return () => {
      ignore = true;
    };
  }, [api]);

  const toggleLearnerProgress = async (studentId: string) => {
    if (expandedStudentId === studentId) {
      setExpandedStudentId(null);
      return;
    }
    setExpandedStudentId(studentId);
    if (progressByStudent[studentId]) return;

    setProgressLoadingId(studentId);
    setProgressError(null);
    try {
      const summary = await api.getTeacherLearnerProgress(studentId);
      setProgressByStudent((current) => ({ ...current, [studentId]: summary }));
    } catch {
      setProgressError("Progress is unavailable for this learner. Refresh and try again.");
    } finally {
      setProgressLoadingId(null);
    }
  };

  const pendingItems = escalations.filter((e) => e.status === "pending");
  const inReviewItems = escalations.filter((e) => e.status === "in_review");
  const resolvedItems = escalations.filter((e) => e.status === "resolved" || e.status === "closed");
  const recentQueue = [...pendingItems, ...inReviewItems].slice(0, 5);

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            Teacher Workspace
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            Welcome{user?.display_name ? `, ${user.display_name}` : ""}. Review student escalations
            and provide curriculum-aligned guidance.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="info">Instructor</Badge>
          <Link to="/teacher/escalations">
            <Button variant="primary" size="sm">
              Open Queue
            </Button>
          </Link>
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

      {/* Real Queue Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 sm:gap-6">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Pending Queue
            </span>
            <AlertCircle className="w-4 h-4 text-warning" />
          </div>
          <div className="text-3xl font-bold text-foreground">
            {loading ? "…" : pendingItems.length}
          </div>
          <p className="text-xs text-foreground-muted">
            Questions waiting for initial teacher review
          </p>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">In Review</span>
            <Clock className="w-4 h-4 text-primary" />
          </div>
          <div className="text-3xl font-bold text-foreground">
            {loading ? "…" : inReviewItems.length}
          </div>
          <p className="text-xs text-foreground-muted">Active reviews currently claimed</p>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">Resolved</span>
            <CheckCircle2 className="w-4 h-4 text-success" />
          </div>
          <div className="text-3xl font-bold text-foreground">
            {loading ? "…" : resolvedItems.length}
          </div>
          <p className="text-xs text-foreground-muted">Completed or closed escalations</p>
        </Card>
      </div>

      <Card className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-3">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Assigned learners</h2>
            <p className="text-xs text-foreground-muted mt-1">
              Learning summaries are available only while a student relationship is active.
            </p>
          </div>
          <Link to="/teacher/learners" className="text-xs font-medium text-primary hover:underline">
            Manage learners
          </Link>
        </div>
        {progressError && (
          <p role="status" className="text-xs text-danger">{progressError}</p>
        )}
        {learners.length === 0 ? (
          <p className="text-xs text-foreground-muted py-3">
            No active learners yet. A student must accept your request before their progress is shared.
          </p>
        ) : (
          <div className="divide-y divide-border">
            {learners.map((learner) => {
              const progress = progressByStudent[learner.student_id];
              const expanded = expandedStudentId === learner.student_id;
              return (
                <div key={learner.id} className="py-3 first:pt-0 last:pb-0 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-foreground">
                        {learner.student_display_name || "Student"}
                      </p>
                      <p className="text-xs text-foreground-muted">
                        {[learner.student_grade_level, learner.student_curriculum]
                          .filter(Boolean)
                          .join(" · ") || "Learner"}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void toggleLearnerProgress(learner.student_id)}
                      className="rounded-lg border border-border px-3 py-2 text-xs font-semibold text-foreground hover:bg-surface-muted"
                    >
                      {progressLoadingId === learner.student_id
                        ? "Loading…"
                        : expanded
                          ? "Hide progress"
                          : "View progress"}
                    </button>
                  </div>
                  {expanded && progress && (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 rounded-xl bg-surface-muted/50 p-3">
                      <div>
                        <p className="text-[10px] uppercase text-foreground-muted">Quiz accuracy</p>
                        <p className="text-lg font-bold text-foreground">
                          {progress.quiz_average_accuracy_percent}%
                        </p>
                        <p className="text-[10px] text-foreground-muted">
                          {progress.quiz_attempts} attempts
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] uppercase text-foreground-muted">Study tasks</p>
                        <p className="text-lg font-bold text-foreground">
                          {progress.study_tasks_completed}/{progress.study_tasks_total}
                        </p>
                        <p className="text-[10px] text-foreground-muted">completed</p>
                      </div>
                      <div>
                        <p className="text-[10px] uppercase text-foreground-muted">Completion</p>
                        <p className="text-lg font-bold text-foreground">
                          {progress.study_tasks_completion_percent}%
                        </p>
                      </div>
                      <div>
                        <p className="text-[10px] uppercase text-foreground-muted">Upcoming</p>
                        <p className="text-lg font-bold text-foreground">
                          {progress.upcoming_study_tasks}
                        </p>
                        <p className="text-[10px] text-foreground-muted">study tasks</p>
                      </div>
                      <p className="col-span-2 sm:col-span-4 text-[10px] text-foreground-muted">
                        Last activity: {progress.last_activity_at
                          ? new Date(progress.last_activity_at).toLocaleString()
                          : "No recorded activity"}
                      </p>
                    </div>
                  )}
                  {expanded && progressLoadingId === learner.student_id && (
                    <p className="text-xs text-foreground-muted">Loading aggregate progress…</p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>

      {/* Active Queue Preview + Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="lg:col-span-2 space-y-4">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
              <GraduationCap className="w-4 h-4 text-primary" />
              <span>Needs Your Attention</span>
            </h2>
            <Link
              to="/teacher/escalations"
              className="text-xs font-medium text-primary hover:underline flex items-center gap-1"
            >
              <span>View all ({escalations.length})</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>

          {loading ? (
            <div className="py-8">
              <Loader text="Loading escalation queue..." />
            </div>
          ) : recentQueue.length === 0 ? (
            <div className="py-8 text-center space-y-1.5">
              <CheckCircle2 className="w-8 h-8 text-success mx-auto opacity-80" />
              <p className="text-sm font-medium text-foreground">No pending escalations</p>
              <p className="text-xs text-foreground-muted">
                New student questions routed to you will appear here.
              </p>
            </div>
          ) : (
            <div className="divide-y divide-border">
              {recentQueue.map((item) => (
                <Link
                  key={item.id}
                  to={`/teacher/escalations/${item.id}`}
                  className="flex items-start justify-between gap-4 py-3 first:pt-0 last:pb-0 hover:bg-surface-muted/40 rounded-lg px-2 -mx-2 transition-colors"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-semibold text-foreground">
                        {item.student_display_name || "Student"}
                      </span>
                      <Badge variant={item.status === "in_review" ? "info" : "warning"}>
                        {item.status === "in_review" ? "In Review" : "Pending"}
                      </Badge>
                    </div>
                    <p className="text-xs text-foreground-muted line-clamp-1">
                      {item.reason || "Student requested teacher review on this session."}
                    </p>
                  </div>
                  <span className="text-[11px] text-foreground-muted shrink-0">
                    {new Date(item.created_at).toLocaleDateString()}
                  </span>
                </Link>
              ))}
            </div>
          )}
        </Card>

        <div className="space-y-4">
          <Card className="space-y-3">
            <h2 className="text-sm font-semibold text-foreground">Quick Links</h2>
            <div className="space-y-2">
              <Link
                to="/teacher/notifications"
                className="flex items-center justify-between rounded-xl border border-border px-3 py-2.5 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors"
              >
                <span className="flex items-center gap-2">
                  <Bell className="w-4 h-4 text-primary" />
                  <span>Notifications</span>
                </span>
                {unreadNotifications > 0 && (
                  <Badge variant="info">{unreadNotifications} unread</Badge>
                )}
              </Link>
              <Link
                to="/teacher/profile"
                className="flex items-center justify-between rounded-xl border border-border px-3 py-2.5 text-xs font-medium text-foreground hover:bg-surface-muted transition-colors"
              >
                <span className="flex items-center gap-2">
                  <User className="w-4 h-4 text-primary" />
                  <span>Instructor Profile</span>
                </span>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>
            </div>
          </Card>

          <Card className="space-y-3">
            <h3 className="text-sm font-semibold text-foreground">Review Guidelines</h3>
            <ul className="text-xs text-foreground-muted space-y-2 list-disc list-inside leading-relaxed">
              <li>
                Provide clear, curriculum-aligned explanations without sharing personal contact
                details.
              </li>
              <li>
                Resolved guidance is posted directly into the student&apos;s session and triggers a
                notification.
              </li>
            </ul>
          </Card>
        </div>
      </div>
    </div>
  );
};
