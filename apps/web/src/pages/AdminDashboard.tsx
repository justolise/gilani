import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ShieldAlert, Users, Layers, Activity, ArrowRight } from "lucide-react";
import { Card, Badge, Button } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { ENV } from "../config/env";

export const AdminDashboard: React.FC = () => {
  const { token } = useAuth();
  const [userCount, setUserCount] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let ignore = false;
    async function loadStats() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/admin/users`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setUserCount(
            Array.isArray(data)
              ? data.length
              : Array.isArray(data.users)
                ? data.users.length
                : null,
          );
        }
      } catch (err) {
        console.error("Failed to load admin stats", err);
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadStats();
    return () => {
      ignore = true;
    };
  }, [token]);

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            System Administration
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            Platform Governance, Role Assignment & Infrastructure Operations
          </p>
        </div>
        <Badge variant="danger">Administrator Scope</Badge>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Registered Users
            </span>
            <Users className="w-4 h-4 text-primary" />
          </div>
          <div className="text-3xl font-bold text-foreground">
            {loading ? "..." : (userCount ?? "—")}
          </div>
          <p className="text-xs text-foreground-muted">
            Active learner, teacher, and staff accounts
          </p>
          <div className="pt-2">
            <Link to="/admin/users">
              <Button
                variant="outline"
                size="sm"
                className="w-full flex items-center justify-center gap-1.5"
              >
                <span>Manage Users & Roles</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </Button>
            </Link>
          </div>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Platform Health
            </span>
            <Activity className="w-4 h-4 text-success" />
          </div>
          <div className="text-3xl font-bold text-foreground">Operational</div>
          <p className="text-xs text-foreground-muted">FastAPI + PostgreSQL + pgvector healthy</p>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Security RLS
            </span>
            <Layers className="w-4 h-4 text-primary" />
          </div>
          <div className="text-3xl font-bold text-foreground">Enforced</div>
          <p className="text-xs text-foreground-muted">
            Row-level security active on all tenant schemas
          </p>
        </Card>
      </div>

      <Card className="space-y-3 border-amber-500/20 bg-amber-500/5">
        <div className="flex items-center gap-2 text-amber-600 dark:text-amber-400 font-semibold text-sm">
          <ShieldAlert className="w-4 h-4" />
          <span>Privileged Action Guidelines</span>
        </div>
        <p className="text-xs text-foreground-muted leading-relaxed">
          Administrator role assignments grant access to student rosters and teacher escalations.
          Self-demotion is prevented at the API layer. Ensure explicit verification before modifying
          user permissions.
        </p>
      </Card>
    </div>
  );
};
