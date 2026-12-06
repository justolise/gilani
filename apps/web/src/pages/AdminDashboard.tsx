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
} from "lucide-react";
import { Card, Badge, Button, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import type {
  AdminPlatformStats,
  DependencyHealthResponse,
  StuckPaymentsResponse,
} from "../api/client";

export const AdminDashboard: React.FC = () => {
  const { api } = useAuth();
  const [userTotal, setUserTotal] = useState<number | null>(null);
  const [stats, setStats] = useState<AdminPlatformStats | null>(null);
  const [depsHealth, setDepsHealth] = useState<DependencyHealthResponse | null>(null);
  const [stuckResult, setStuckResult] = useState<StuckPaymentsResponse | null>(null);
  const [checkingStuck, setCheckingStuck] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function loadStats() {
      try {
        const [usersRes, statsRes, healthRes] = await Promise.allSettled([
          api.listAdminUsers(),
          api.getAdminStats(),
          api.getHealthDependencies(),
        ]);

        if (!ignore) {
          if (usersRes.status === "fulfilled") {
            setUserTotal(usersRes.value.total);
          }
          if (statsRes.status === "fulfilled") {
            setStats(statsRes.value);
          }
          if (healthRes.status === "fulfilled") {
            setDepsHealth(healthRes.value);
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
  }, [api]);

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
        <Badge variant="danger">Administrator Scope</Badge>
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

        {stuckResult && (
          <p className="text-xs text-foreground-muted">
            Stuck pending payments (&gt;30 min):{" "}
            <span className="font-semibold text-foreground">{stuckResult.stuck_count}</span>
          </p>
        )}
      </Card>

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
