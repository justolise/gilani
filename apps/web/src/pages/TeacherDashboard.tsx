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
import type { TeacherEscalationItem } from "../api/client";

export const TeacherDashboard: React.FC = () => {
  const { user, api } = useAuth();
  const [escalations, setEscalations] = useState<TeacherEscalationItem[]>([]);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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
