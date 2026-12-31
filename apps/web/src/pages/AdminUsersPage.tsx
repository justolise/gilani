import React, { useEffect, useState } from "react";
import {
  Shield,
  User,
  RefreshCw,
  Search,
  Gauge,
  AlertCircle,
  CheckCircle2,
  RotateCcw,
  Crown,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import {
  Card,
  Badge,
  Button,
  EmptyState,
  Input,
  Loader,
  Modal,
  PaginationBar,
} from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { AdminUserProfile, AdminUserRateLimitsResponse } from "../api/client";

const ROLE_OPTIONS: AdminUserProfile["role"][] = ["student", "teacher", "admin"];
const PAGE_SIZE = 20;

export const AdminUsersPage: React.FC = () => {
  const { api, user: currentUser } = useAuth();
  const toast = useToast();
  const [users, setUsers] = useState<AdminUserProfile[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [query, setQuery] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | AdminUserProfile["role"]>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  // Role modal state
  const [roleTarget, setRoleTarget] = useState<AdminUserProfile | null>(null);
  const [selectedRole, setSelectedRole] = useState<AdminUserProfile["role"]>("student");
  const [roleReason, setRoleReason] = useState("");
  const [savingRole, setSavingRole] = useState(false);

  // Account status modal state
  const [statusTarget, setStatusTarget] = useState<AdminUserProfile | null>(null);
  const [statusReason, setStatusReason] = useState("");
  const [savingStatus, setSavingStatus] = useState(false);

  // Plan modal state
  const [planTarget, setPlanTarget] = useState<AdminUserProfile | null>(null);
  const [selectedPlan, setSelectedPlan] = useState<"free" | "pro">("pro");
  const [planDays, setPlanDays] = useState("30");
  const [savingPlan, setSavingPlan] = useState(false);

  // Rate limits modal state
  const [quotaTarget, setQuotaTarget] = useState<AdminUserProfile | null>(null);
  const [quotaData, setQuotaData] = useState<AdminUserRateLimitsResponse | null>(null);
  const [loadingQuota, setLoadingQuota] = useState(false);
  const [resettingQuota, setResettingQuota] = useState(false);

  const loadUsers = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.listAdminUsers({
        limit: PAGE_SIZE,
        offset: (targetPage - 1) * PAGE_SIZE,
      });
      setUsers(res.users || []);
      setTotal(res.total || 0);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load user directory.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    async function init() {
      setLoading(true);
      try {
        const res = await api.listAdminUsers({
          limit: PAGE_SIZE,
          offset: (page - 1) * PAGE_SIZE,
        });
        if (!ignore) {
          setUsers(res.users || []);
          setTotal(res.total || 0);
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load user directory.");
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
  }, [api, toast, page]);

  const openRoleModal = (profile: AdminUserProfile) => {
    setRoleTarget(profile);
    setSelectedRole(profile.role);
    setRoleReason("");
    setFeedback(null);
    setError(null);
  };

  const handleSaveRole = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!roleTarget) return;
    if (roleTarget.user_id === currentUser?.id && selectedRole !== "admin") {
      setError("Self-demotion is prohibited: you cannot remove your own admin role.");
      return;
    }

    setSavingRole(true);
    setError(null);
    setFeedback(null);
    try {
      await api.updateAdminUserRole(roleTarget.user_id, {
        role: selectedRole,
        reason: roleReason.trim() || undefined,
      });
      setRoleTarget(null);
      const msg = `Updated ${roleTarget.email || roleTarget.display_name || "user"} role to ${selectedRole}.`;
      setFeedback(msg);
      toast.success(msg);
      await loadUsers();
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update user role.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSavingRole(false);
    }
  };

  const openStatusModal = (profile: AdminUserProfile) => {
    setStatusTarget(profile);
    setStatusReason("");
    setError(null);
    setFeedback(null);
  };

  const handleSaveStatus = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!statusTarget) return;
    const nextStatus = statusTarget.status === "suspended" ? "active" : "suspended";
    if (statusReason.trim().length < 5) {
      setError("Enter an audit reason of at least five characters.");
      return;
    }

    setSavingStatus(true);
    setError(null);
    try {
      const result = await api.updateAdminUserStatus(statusTarget.user_id, {
        status: nextStatus,
        reason: statusReason.trim(),
      });
      setStatusTarget(null);
      const message =
        nextStatus === "suspended"
          ? `Suspended account. ${result.revoked_assignments} learning relationships and ${result.revoked_memberships} school memberships were revoked.`
          : "Account reactivated. Previous learning relationships remain revoked.";
      setFeedback(message);
      toast.success(message);
      await loadUsers();
    } catch (err: unknown) {
      const message = getFriendlyErrorMessage(err, "Could not update account status.");
      setError(message);
      toast.error(message);
    } finally {
      setSavingStatus(false);
    }
  };

  const openQuotaModal = async (profile: AdminUserProfile) => {
    setQuotaTarget(profile);
    setQuotaData(null);
    setLoadingQuota(true);
    setError(null);
    try {
      const res = await api.getAdminUserRateLimits(profile.user_id);
      setQuotaData(res);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not inspect rate limits.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoadingQuota(false);
    }
  };

  const handleResetQuota = async () => {
    if (!quotaTarget) return;
    setResettingQuota(true);
    setError(null);
    try {
      await api.resetAdminUserRateLimits(quotaTarget.user_id);
      const refreshed = await api.getAdminUserRateLimits(quotaTarget.user_id);
      setQuotaData(refreshed);
      const msg = `Daily rate limits reset for ${quotaTarget.email || quotaTarget.display_name || quotaTarget.user_id}.`;
      setFeedback(msg);
      toast.success(msg);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not reset rate limits.");
      setError(msg);
      toast.error(msg);
    } finally {
      setResettingQuota(false);
    }
  };

  const openPlanModal = (profile: AdminUserProfile) => {
    setPlanTarget(profile);
    setSelectedPlan(profile.plan_key === "pro" ? "pro" : "free");
    setPlanDays("30");
    setFeedback(null);
    setError(null);
  };

  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!planTarget) return;
    setSavingPlan(true);
    setError(null);
    try {
      const days = Math.max(1, Number(planDays) || 30);
      await api.updateAdminUserPlan(planTarget.user_id, {
        plan_key: selectedPlan,
        duration_days: days,
      });
      setUsers((prev) =>
        prev.map((u) => (u.user_id === planTarget.user_id ? { ...u, plan_key: selectedPlan } : u)),
      );
      const msg = `Updated ${planTarget.email || planTarget.display_name || planTarget.user_id} to ${selectedPlan.toUpperCase()} plan.`;
      setFeedback(msg);
      toast.success(msg);
      setPlanTarget(null);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update user plan.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSavingPlan(false);
    }
  };

  const filtered = users.filter((u) => {
    const matchesRole = roleFilter === "all" || u.role === roleFilter;
    const term = query.trim().toLowerCase();
    const matchesQuery =
      !term ||
      (u.email || "").toLowerCase().includes(term) ||
      (u.display_name || "").toLowerCase().includes(term) ||
      u.user_id.toLowerCase().includes(term);
    return matchesRole && matchesQuery;
  });

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <Shield className="size-5 text-danger" />
            <span>Users, Roles &amp; Quotas</span>
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            {total} total accounts. Assign authoritative roles and inspect or reset daily quotas.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => loadUsers(page)}
          disabled={loading}
          className="gap-1.5"
        >
          <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </Button>
      </div>

      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-sm">
          <Search className="size-4 text-foreground-muted absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search by name, email, or user ID..."
            className="w-full rounded-xl border border-border bg-surface pl-9 pr-3.5 py-2 text-xs text-foreground placeholder:text-foreground-muted focus:outline-none focus:ring-2 focus:ring-primary/40"
          />
        </div>

        <div className="flex flex-wrap items-center gap-1 rounded-xl border border-border bg-surface p-1">
          {(["all", "student", "teacher", "admin"] as const).map((r) => (
            <button
              key={r}
              type="button"
              onClick={() => setRoleFilter(r)}
              className={`rounded-lg px-3 py-1 text-xs font-semibold capitalize transition-colors cursor-pointer ${
                roleFilter === r
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              {r}
            </button>
          ))}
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

      {feedback && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success/30 bg-success/10 px-4 py-3 text-xs font-medium text-success"
        >
          <CheckCircle2 className="size-4 shrink-0" />
          <span>{feedback}</span>
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading user directory..." />
        </Card>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<User className="size-6" />}
          title="No matching users"
          description="Try clearing your search query or switching the role filter."
        />
      ) : (
        <>
          <div className="grid gap-3">
            {filtered.map((u) => {
              const isSelf = u.user_id === currentUser?.id;
              return (
                <Card
                  key={u.user_id}
                  className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 p-4 min-w-0"
                >
                  <div className="flex items-start sm:items-center gap-3 min-w-0">
                    <div className="size-10 shrink-0 rounded-xl bg-surface-muted border border-border flex items-center justify-center text-foreground">
                      <User className="size-5" />
                    </div>
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2 min-w-0">
                        <span className="text-sm font-semibold text-foreground wrap-break-word">
                          {u.display_name || u.email || "Unnamed User"}
                        </span>
                        <Badge
                          variant={
                            u.role === "admin"
                              ? "danger"
                              : u.role === "teacher"
                                ? "warning"
                                : "neutral"
                          }
                          className="capitalize"
                        >
                          {u.role}
                        </Badge>
                        <Badge
                          variant={u.plan_key === "pro" ? "success" : "neutral"}
                          className="uppercase"
                        >
                          {u.plan_key || "free"}
                        </Badge>
                        <Badge variant={u.status === "suspended" ? "danger" : "success"}>
                          {u.status}
                        </Badge>
                        {isSelf && <Badge variant="info">You</Badge>}
                      </div>
                      <p className="text-xs text-foreground-muted wrap-break-word">
                        {u.email || "No email"} · {u.conversation_count} threads
                        {u.curriculum ? ` · ${u.curriculum}` : ""} · Joined{" "}
                        {new Date(u.created_at).toLocaleDateString()}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => openQuotaModal(u)}
                      className="gap-1.5"
                    >
                      <Gauge className="size-3.5" />
                      <span>Quotas</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => openPlanModal(u)}
                      className="gap-1.5"
                    >
                      <Crown className="size-3.5 text-warning" />
                      <span>Plan</span>
                    </Button>
                    {!isSelf && (
                      <>
                        <Button variant="secondary" size="sm" onClick={() => openRoleModal(u)}>
                          Change Role
                        </Button>
                        <Button
                          variant={u.status === "suspended" ? "outline" : "danger"}
                          size="sm"
                          onClick={() => openStatusModal(u)}
                        >
                          {u.status === "suspended" ? "Reactivate" : "Suspend"}
                        </Button>
                      </>
                    )}
                  </div>
                </Card>
              );
            })}
          </div>
          <PaginationBar
            page={page}
            pageSize={PAGE_SIZE}
            itemCount={users.length}
            total={total}
            loading={loading}
            onPageChange={(next) => setPage(next)}
          />
        </>
      )}

      {/* Role Assignment Modal */}
      <Modal
        isOpen={Boolean(roleTarget)}
        onClose={() => setRoleTarget(null)}
        title="Assign User Role"
        description={
          roleTarget
            ? `Update authoritative role for ${roleTarget.email || roleTarget.display_name || roleTarget.user_id}`
            : undefined
        }
      >
        <form onSubmit={handleSaveRole} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold text-foreground">Target Role</label>
            <select
              value={selectedRole}
              onChange={(e) => setSelectedRole(e.target.value as AdminUserProfile["role"])}
              className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
            >
              {ROLE_OPTIONS.map((r) => (
                <option key={r} value={r}>
                  {r.charAt(0).toUpperCase() + r.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <Input
            label="Audit Reason (optional)"
            value={roleReason}
            onChange={(e) => setRoleReason(e.target.value)}
            placeholder="e.g. Verified secondary school mathematics teacher"
            maxLength={500}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setRoleTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={savingRole}>
              {savingRole ? "Saving…" : "Save Role"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Account Status Modal */}
      <Modal
        isOpen={Boolean(statusTarget)}
        onClose={() => setStatusTarget(null)}
        title={statusTarget?.status === "suspended" ? "Reactivate Account" : "Suspend Account"}
        description={
          statusTarget
            ? `Update access for ${statusTarget.email || statusTarget.display_name || statusTarget.user_id}. Suspending revokes active learning relationships and school memberships.`
            : undefined
        }
      >
        <form onSubmit={handleSaveStatus} className="space-y-4">
          <Input
            label="Audit reason (required)"
            value={statusReason}
            onChange={(e) => setStatusReason(e.target.value)}
            placeholder="Explain the account status change"
            minLength={5}
            maxLength={500}
            required
          />
          <p className="text-xs text-foreground-muted">
            Reactivation does not restore revoked teacher-student relationships. Students must
            approve any new relationship request.
          </p>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setStatusTarget(null)}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant={statusTarget?.status === "suspended" ? "primary" : "danger"}
              size="sm"
              disabled={savingStatus || statusReason.trim().length < 5}
            >
              {savingStatus
                ? "Saving…"
                : statusTarget?.status === "suspended"
                  ? "Reactivate Account"
                  : "Suspend Account"}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Rate Limits Modal */}
      <Modal
        isOpen={Boolean(quotaTarget)}
        onClose={() => setQuotaTarget(null)}
        title="User Rate Limits"
        description={
          quotaTarget
            ? `${quotaTarget.email || quotaTarget.display_name || quotaTarget.user_id}`
            : undefined
        }
      >
        {loadingQuota ? (
          <div className="py-8">
            <Loader text="Fetching quota usage..." />
          </div>
        ) : quotaData ? (
          <div className="space-y-4">
            <div className="flex items-center justify-between text-xs">
              <span className="text-foreground-muted">Active Plan</span>
              <Badge variant="info" className="uppercase">
                {quotaData.plan}
              </Badge>
            </div>
            <div className="space-y-2.5">
              {quotaData.quotas.map((q) => (
                <div
                  key={q.action}
                  className="flex items-center justify-between rounded-xl border border-border bg-surface-muted/50 px-3.5 py-2.5 text-xs"
                >
                  <span className="font-semibold capitalize text-foreground">{q.action}</span>
                  <span className="text-foreground-muted">
                    {q.used} used / {q.limit} limit ({q.remaining} remaining)
                  </span>
                </div>
              ))}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setQuotaTarget(null)}>
                Close
              </Button>
              <Button
                variant="danger"
                size="sm"
                onClick={handleResetQuota}
                disabled={resettingQuota}
                className="gap-1.5"
              >
                <RotateCcw className="size-3.5" />
                <span>{resettingQuota ? "Resetting…" : "Reset Quotas"}</span>
              </Button>
            </div>
          </div>
        ) : (
          <p className="text-xs text-foreground-muted">No quota data available.</p>
        )}
      </Modal>

      {/* Plan Promotion Modal */}
      <Modal
        isOpen={Boolean(planTarget)}
        onClose={() => setPlanTarget(null)}
        title="Manage Subscription Plan"
        description={
          planTarget
            ? `Manually promote or update plan for ${planTarget.email || planTarget.display_name || planTarget.user_id}`
            : undefined
        }
      >
        <form onSubmit={handleSavePlan} className="space-y-4">
          <div className="space-y-1.5">
            <label className="block text-xs font-semibold text-foreground">Target Plan</label>
            <select
              value={selectedPlan}
              onChange={(e) => setSelectedPlan(e.target.value as "free" | "pro")}
              className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
            >
              <option value="pro">Pro Plan (50 msgs/day, priority access)</option>
              <option value="free">Free Plan (10 msgs/day)</option>
            </select>
          </div>

          {selectedPlan === "pro" && (
            <Input
              label="Duration (days)"
              type="number"
              min={1}
              max={3650}
              value={planDays}
              onChange={(e) => setPlanDays(e.target.value)}
            />
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="outline" size="sm" onClick={() => setPlanTarget(null)}>
              Cancel
            </Button>
            <Button type="submit" size="sm" disabled={savingPlan}>
              {savingPlan ? "Saving…" : "Save Plan"}
            </Button>
          </div>
        </form>
      </Modal>
    </div>
  );
};
