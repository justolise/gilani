import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ShieldAlert,
  Users,
  MessageSquare,
  FileText,
  GraduationCap,
  CreditCard,
  Mail,
  ArrowRight,
  AlertCircle,
  Activity,
  Crown,
} from "lucide-react";
import { Card, Badge, Button, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type {
  AdminDailyActivityItem,
  AdminNotificationHealthResponse,
  AdminPlatformReportResponse,
  AdminPlatformStats,
  AdminUserProfile,
  DependencyHealthResponse,
  StuckPaymentsResponse,
} from "../api/client";

export const AdminDashboard: React.FC = () => {
  const { api, user: currentUser } = useAuth();
  const toast = useToast();
  const [userTotal, setUserTotal] = useState<number | null>(null);
  const [users, setUsers] = useState<AdminUserProfile[]>([]);
  const [selectedUserId, setSelectedUserId] = useState("");
  const [promoRole, setPromoRole] = useState<AdminUserProfile["role"]>("teacher");
  const [promoRoleReason, setPromoRoleReason] = useState("");
  const [promoPlan, setPromoPlan] = useState<"pro" | "free">("pro");
  const [promoting, setPromoting] = useState(false);
  const [stats, setStats] = useState<AdminPlatformStats | null>(null);
  const [depsHealth, setDepsHealth] = useState<DependencyHealthResponse | null>(null);
  const [notificationHealth, setNotificationHealth] =
    useState<AdminNotificationHealthResponse | null>(null);
  const [activityReport, setActivityReport] = useState<AdminPlatformReportResponse | null>(null);
  const [telemetry, setTelemetry] = useState<Awaited<
    ReturnType<typeof api.getAdminTelemetry>
  > | null>(null);
  const [stuckResult, setStuckResult] = useState<StuckPaymentsResponse | null>(null);
  const [checkingStuck, setCheckingStuck] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function loadStats() {
      try {
        const [
          usersRes,
          statsRes,
          healthRes,
          telemetryRes,
          notificationHealthRes,
          activityReportRes,
        ] = await Promise.allSettled([
          api.listAdminUsers({ limit: 50, offset: 0 }),
          api.getAdminStats(),
          api.getHealthDependencies(),
          api.getAdminTelemetry(50),
          api.getAdminNotificationHealth(),
          api.getAdminActivityReport(30),
        ]);

        if (!ignore) {
          if (usersRes.status === "fulfilled") {
            setUserTotal(usersRes.value.total);
            const list = usersRes.value.users || [];
            setUsers(list);
            const firstOther = list.find((u) => u.user_id !== currentUser?.id) || list[0];
            if (firstOther) {
              setSelectedUserId(firstOther.user_id);
            }
          }
          if (statsRes.status === "fulfilled") {
            setStats(statsRes.value);
          }
          if (healthRes.status === "fulfilled") {
            setDepsHealth(healthRes.value);
          }
          if (telemetryRes.status === "fulfilled") {
            setTelemetry(telemetryRes.value);
          }
          if (notificationHealthRes.status === "fulfilled") {
            setNotificationHealth(notificationHealthRes.value);
          }
          if (activityReportRes.status === "fulfilled") {
            setActivityReport(activityReportRes.value);
          }
          if (usersRes.status === "rejected" && statsRes.status === "rejected") {
            setError("Unable to load platform administration metrics.");
          }
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadStats();
    return () => {
      ignore = true;
    };
  }, [api, currentUser?.id]);

  const handleQuickPromoteRole = async () => {
    if (!selectedUserId) return;
    if (!promoRoleReason.trim()) {
      toast.error("Enter a reason for this role change.");
      return;
    }
    setPromoting(true);
    try {
      await api.updateAdminUserRole(selectedUserId, {
        role: promoRole,
        reason: promoRoleReason.trim(),
      });
      setPromoRoleReason("");
      setUsers((prev) =>
        prev.map((u) => (u.user_id === selectedUserId ? { ...u, role: promoRole } : u)),
      );
      toast.success(`User role updated to ${promoRole}.`);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update user role."));
    } finally {
      setPromoting(false);
    }
  };

  const handleQuickPromotePlan = async () => {
    if (!selectedUserId) return;
    setPromoting(true);
    try {
      await api.updateAdminUserPlan(selectedUserId, { plan_key: promoPlan, duration_days: 30 });
      setUsers((prev) =>
        prev.map((u) => (u.user_id === selectedUserId ? { ...u, plan_key: promoPlan } : u)),
      );
      toast.success(`User plan updated to ${promoPlan.toUpperCase()}.`);
    } catch (err: unknown) {
      toast.error(getFriendlyErrorMessage(err, "Unable to update user plan."));
    } finally {
      setPromoting(false);
    }
  };

  const handleRunStuckCheck = async () => {
    setCheckingStuck(true);
    try {
      const res = await api.checkStuckPayments(30);
      setStuckResult(res);
    } catch {
      setError("Failed to run stuck payments diagnostic.");
    } finally {
      setCheckingStuck(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            System Administration
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            Platform Governance, Role Assignment &amp; Operations Console
          </p>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-xs font-medium text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading platform telemetry..." />
        </Card>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-5">
          <Card className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground-muted uppercase">
                Registered Users
              </span>
              <Users className="w-4 h-4 text-primary" />
            </div>
            <div className="text-3xl font-bold text-foreground">{userTotal ?? "—"}</div>
            <p className="text-xs text-foreground-muted">Students, teachers, and admins</p>
          </Card>

          <Card className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground-muted uppercase">
                Conversations
              </span>
              <MessageSquare className="w-4 h-4 text-primary" />
            </div>
            <div className="text-3xl font-bold text-foreground">
              {stats?.total_conversations ?? "—"}
            </div>
            <p className="text-xs text-foreground-muted">
              {stats ? `${stats.total_messages} total messages` : "Tutor sessions"}
            </p>
          </Card>

          <Card className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground-muted uppercase">
                Study Notes
              </span>
              <FileText className="w-4 h-4 text-success" />
            </div>
            <div className="text-3xl font-bold text-foreground">{stats?.total_notes ?? "—"}</div>
            <p className="text-xs text-foreground-muted">Uploaded knowledge documents</p>
          </Card>

          <Card className="space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-foreground-muted uppercase">
                Open Escalations
              </span>
              <GraduationCap className="w-4 h-4 text-warning" />
            </div>
            <div className="text-3xl font-bold text-foreground">
              {stats?.open_escalations ?? "—"}
            </div>
            <p className="text-xs text-foreground-muted">
              {stats ? `${stats.total_escalations} total escalations` : "Support queue"}
            </p>
          </Card>
        </div>
      )}

      {/* Operational Workspaces */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card className="flex flex-col justify-between space-y-4">
          <div className="space-y-1.5">
            <Users className="w-5 h-5 text-primary" />
            <h2 className="text-sm font-semibold text-foreground">Users &amp; Roles</h2>
            <p className="text-xs text-foreground-muted">
              Assign roles and inspect or reset per-user daily quotas.
            </p>
          </div>
          <Link to="/admin/users">
            <Button variant="outline" size="sm" className="w-full justify-between">
              <span>Open Directory</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          </Link>
        </Card>

        <Card className="flex flex-col justify-between space-y-4">
          <div className="space-y-1.5">
            <GraduationCap className="w-5 h-5 text-warning" />
            <h2 className="text-sm font-semibold text-foreground">Escalations</h2>
            <p className="text-xs text-foreground-muted">
              Monitor all platform escalations and step in when needed.
            </p>
          </div>
          <Link to="/admin/escalations">
            <Button variant="outline" size="sm" className="w-full justify-between">
              <span>Inspect Queue</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          </Link>
        </Card>

        <Card className="flex flex-col justify-between space-y-4">
          <div className="space-y-1.5">
            <CreditCard className="w-5 h-5 text-success" />
            <h2 className="text-sm font-semibold text-foreground">Payments &amp; Stuck Check</h2>
            <p className="text-xs text-foreground-muted">
              Audit M-Pesa transactions and detect stuck pending checkouts.
            </p>
          </div>
          <Link to="/admin/payments">
            <Button variant="outline" size="sm" className="w-full justify-between">
              <span>View Ledger</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          </Link>
        </Card>

        <Card className="flex flex-col justify-between space-y-4">
          <div className="space-y-1.5">
            <Mail className="w-5 h-5 text-primary" />
            <h2 className="text-sm font-semibold text-foreground">Communications</h2>
            <p className="text-xs text-foreground-muted">
              Review contact form submissions and newsletter subscribers.
            </p>
          </div>
          <Link to="/admin/communications">
            <Button variant="outline" size="sm" className="w-full justify-between">
              <span>Open Inbox</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Button>
          </Link>
        </Card>
      </div>

      <Card className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <Activity className="w-4 h-4 text-primary" />
            <span>Platform Diagnostics &amp; Maintenance</span>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={handleRunStuckCheck}
            disabled={checkingStuck}
          >
            {checkingStuck ? "Checking..." : "Run Stuck Payment Check"}
          </Button>
        </div>

        {depsHealth?.dependencies && (
          <div className="flex flex-wrap gap-2">
            {Object.entries(depsHealth.dependencies).map(([dep, depStatus]) => (
              <Badge
                key={dep}
                variant={
                  depStatus === "ok" || depStatus === "configured"
                    ? "success"
                    : depStatus === "unconfigured"
                      ? "warning"
                      : "danger"
                }
              >
                {dep}: {depStatus}
              </Badge>
            ))}
          </div>
        )}

        {notificationHealth && (
          <div className="rounded-xl border border-border bg-surface-muted/40 p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-semibold uppercase text-foreground-muted">
                Notification delivery health
              </h3>
              <Badge
                variant={
                  notificationHealth.failed_outbox_events > 0 ||
                  notificationHealth.failed_email_deliveries_24h > 0
                    ? "danger"
                    : notificationHealth.pending_outbox_events > 0
                      ? "warning"
                      : "success"
                }
              >
                {notificationHealth.failed_outbox_events > 0 ||
                notificationHealth.failed_email_deliveries_24h > 0
                  ? "Delivery failures"
                  : notificationHealth.pending_outbox_events > 0
                    ? "Pending queue"
                    : "Healthy"}
              </Badge>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div>
                <p className="text-[10px] uppercase text-foreground-muted">Pending</p>
                <p className="text-xl font-bold text-foreground">
                  {notificationHealth.pending_outbox_events}
                </p>
              </div>
              <div>
                <p className="text-[10px] uppercase text-foreground-muted">Due to retry</p>
                <p className="text-xl font-bold text-foreground">
                  {notificationHealth.due_outbox_events}
                </p>
              </div>
              <div>
                <p className="text-[10px] uppercase text-foreground-muted">Failed outbox</p>
                <p className="text-xl font-bold text-foreground">
                  {notificationHealth.failed_outbox_events}
                </p>
              </div>
              <div>
                <p className="text-[10px] uppercase text-foreground-muted">Failed email (24h)</p>
                <p className="text-xl font-bold text-foreground">
                  {notificationHealth.failed_email_deliveries_24h}
                </p>
              </div>
            </div>
            <p className="text-[10px] text-foreground-muted">
              {notificationHealth.processed_outbox_events_24h} events processed in the last 24
              hours.
              {notificationHealth.oldest_pending_at
                ? ` Oldest pending event: ${new Date(notificationHealth.oldest_pending_at).toLocaleString()}.`
                : ""}
            </p>
          </div>
        )}

        {activityReport && (
          <Card className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold text-foreground">Platform activity report</h2>
                <p className="text-xs text-foreground-muted">
                  Daily activity over the last {activityReport.period_days} days
                </p>
              </div>
              <Badge variant="neutral">30-day report</Badge>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
              {[
                ["New users", activityReport.totals.new_users],
                ["Conversations", activityReport.totals.conversations],
                ["Messages", activityReport.totals.messages],
                ["Quiz attempts", activityReport.totals.quiz_attempts],
                ["Study items completed", activityReport.totals.completed_study_items],
              ].map(([label, value]) => (
                <div key={String(label)} className="rounded-lg bg-surface-muted/50 p-3">
                  <p className="text-[10px] uppercase text-foreground-muted">{String(label)}</p>
                  <p className="text-xl font-bold text-foreground">
                    {Number(value).toLocaleString()}
                  </p>
                </div>
              ))}
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <p className="text-foreground-muted">
                Pending teacher applications:{" "}
                <strong className="text-foreground">
                  {activityReport.pending_teacher_applications}
                </strong>
              </p>
              <p className="text-foreground-muted">
                Pending school memberships:{" "}
                <strong className="text-foreground">
                  {activityReport.pending_school_memberships}
                </strong>
              </p>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-border text-left text-foreground-muted">
                    <th className="py-2 pr-3">Date</th>
                    <th className="py-2 px-2 text-right">Users</th>
                    <th className="py-2 px-2 text-right">Chats</th>
                    <th className="py-2 px-2 text-right">Messages</th>
                    <th className="py-2 px-2 text-right">Quizzes</th>
                    <th className="py-2 pl-2 text-right">Study tasks</th>
                  </tr>
                </thead>
                <tbody>
                  {activityReport.daily
                    .slice(-7)
                    .reverse()
                    .map((day: AdminDailyActivityItem) => (
                      <tr key={day.date} className="border-b border-border/60">
                        <td className="py-2 pr-3 text-foreground">{day.date}</td>
                        <td className="py-2 px-2 text-right">{day.new_users}</td>
                        <td className="py-2 px-2 text-right">{day.conversations}</td>
                        <td className="py-2 px-2 text-right">{day.messages}</td>
                        <td className="py-2 px-2 text-right">{day.quiz_attempts}</td>
                        <td className="py-2 pl-2 text-right">{day.completed_study_items}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {stuckResult && (
          <p className="text-xs text-foreground-muted">
            Stuck pending payments (&gt;30 min):{" "}
            <span className="font-semibold text-foreground">{stuckResult.stuck_count}</span>
          </p>
        )}
      </Card>

      {users.length > 0 && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
              <Crown className="w-4 h-4 text-warning" />
              <span>Quick User Promotion (Role &amp; Pro Plan)</span>
            </div>
            <Link to="/admin/users" className="text-xs font-medium text-primary hover:underline">
              Open full directory →
            </Link>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
            <div className="space-y-1">
              <label className="block text-xs font-medium text-foreground-muted">Select User</label>
              <select
                value={selectedUserId}
                onChange={(e) => {
                  setSelectedUserId(e.target.value);
                  setPromoRoleReason("");
                }}
                className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
              >
                {users.map((u) => (
                  <option key={u.user_id} value={u.user_id}>
                    {u.display_name || u.email || u.user_id.slice(0, 8)} ({u.role} ·{" "}
                    {u.plan_key || "free"})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex flex-wrap items-end gap-2">
              <div className="flex-1 min-w-30 space-y-1">
                <label className="block text-xs font-medium text-foreground-muted">Role</label>
                <select
                  value={promoRole}
                  onChange={(e) => setPromoRole(e.target.value as AdminUserProfile["role"])}
                  className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                >
                  <option value="student">Student</option>
                  <option value="teacher">Teacher</option>
                  <option value="admin">Admin</option>
                </select>
              </div>
              <div className="flex-1 min-w-40 space-y-1">
                <label className="block text-xs font-medium text-foreground-muted">
                  Audit reason (required)
                </label>
                <input
                  value={promoRoleReason}
                  onChange={(e) => setPromoRoleReason(e.target.value)}
                  maxLength={500}
                  placeholder="Why is this role change necessary?"
                  className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                />
              </div>
              <Button
                variant="secondary"
                size="sm"
                disabled={promoting || !selectedUserId || selectedUserId === currentUser?.id}
                onClick={handleQuickPromoteRole}
              >
                Apply Role
              </Button>
            </div>

            <div className="flex flex-wrap items-end gap-2">
              <div className="flex-1 min-w-30 space-y-1">
                <label className="block text-xs font-medium text-foreground-muted">Plan</label>
                <select
                  value={promoPlan}
                  onChange={(e) => setPromoPlan(e.target.value as "free" | "pro")}
                  className="w-full rounded-xl border border-border bg-surface px-3 py-2 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
                >
                  <option value="pro">Pro (30 days)</option>
                  <option value="free">Free</option>
                </select>
              </div>
              <Button
                variant="primary"
                size="sm"
                disabled={promoting || !selectedUserId}
                onClick={handleQuickPromotePlan}
              >
                Apply Plan
              </Button>
            </div>
          </div>
        </Card>
      )}

      {telemetry && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Activity className="w-4 h-4 text-primary" />
              <h2 className="text-sm font-semibold text-foreground">AI Telemetry (Recent Turns)</h2>
            </div>
            <div className="flex flex-wrap gap-2 text-xs text-foreground-muted">
              <span>Sampled: {telemetry.sampled_turns}</span>
              <span>· Tokens: {telemetry.total_tokens.toLocaleString()}</span>
              <span>· Truncated/Continued: {telemetry.truncated_turns}</span>
            </div>
          </div>
          {Object.keys(telemetry.models).length > 0 && (
            <div className="flex flex-wrap gap-2">
              {Object.entries(telemetry.models).map(([modelName, count]) => (
                <Badge key={modelName} variant="neutral">
                  {modelName}: {count}
                </Badge>
              ))}
            </div>
          )}
          {telemetry.recent_turns.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border text-foreground-muted">
                    <th className="py-1.5 pr-3">Model</th>
                    <th className="py-1.5 pr-3">Tokens</th>
                    <th className="py-1.5 pr-3">Finish</th>
                    <th className="py-1.5">Chars</th>
                  </tr>
                </thead>
                <tbody>
                  {telemetry.recent_turns.map((turn) => (
                    <tr key={turn.id} className="border-b border-border/50 last:border-0">
                      <td className="py-1.5 pr-3 font-medium text-foreground">{turn.model}</td>
                      <td className="py-1.5 pr-3">{turn.total_tokens.toLocaleString()}</td>
                      <td className="py-1.5 pr-3">{turn.finish_reason}</td>
                      <td className="py-1.5">{turn.response_length.toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}

      <Card className="space-y-3 border-warning/30 bg-warning/5">
        <div className="flex items-center gap-2 text-warning font-semibold text-sm">
          <ShieldAlert className="w-4 h-4" />
          <span>Privileged Action Guidelines</span>
        </div>
        <p className="text-xs text-foreground-muted leading-relaxed">
          Role modifications and rate-limit resets are permanently recorded in the audit log.
          Self-demotion is blocked by the API. Private student conversation transcripts are never
          exposed in broad directory views.
        </p>
      </Card>
    </div>
  );
};
