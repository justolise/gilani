import React, { useState, useEffect } from "react";
import { useAuth } from "../context/useAuth";
import { Shield, User, RefreshCw } from "lucide-react";
import { Card, Badge } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ENV } from "../config/env";

interface AdminUser {
  id: string;
  email: string | null;
  display_name: string | null;
  roles: string[];
  status: string;
  created_at: string;
}

export const AdminUsersPage: React.FC = () => {
  const { token, user: currentUser } = useAuth();
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchUsers = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/admin/users`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error("Failed to load user directory");
      const data = await res.json();
      setUsers(data as unknown as AdminUser[]);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Error fetching users");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/admin/users`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setUsers(data as unknown as AdminUser[]);
        }
      } catch (err: unknown) {
        if (!ignore) setError(err instanceof Error ? err.message : "Error fetching users");
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [token]);

  const handleToggleRole = async (targetUserId: string, targetCurrentRoles: string[]) => {
    if (targetUserId === currentUser?.id) {
      alert("Self-demotion protection: You cannot alter your own admin privileges.");
      return;
    }

    const isTeacher = targetCurrentRoles.includes("teacher");
    const updatedRoles = isTeacher
      ? targetCurrentRoles.filter((r) => r !== "teacher")
      : [...targetCurrentRoles, "teacher"];

    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/admin/users/${targetUserId}/role`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ roles: updatedRoles }),
      });
      if (!res.ok) throw new Error("Failed to update user role");
      await fetchUsers();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Role modification failed");
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold font-serif tracking-tight text-[var(--foreground)] flex items-center gap-2">
            <Shield className="size-5 text-rose-600 dark:text-rose-400" />
            Admin User Management & Role Elevation
          </h2>
          <p className="text-xs text-[var(--muted-foreground)] mt-0.5">
            Audit user accounts, assign educational roles (`teacher`), and inspect system
            privileges.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={fetchUsers} disabled={loading}>
          <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          <span>Refresh</span>
        </Button>
      </div>

      {error && (
        <div className="rounded-xl border border-[var(--destructive)] bg-[var(--destructive)]/10 p-3.5 text-xs text-[var(--destructive)]">
          {error}
        </div>
      )}

      {loading ? (
        <Card className="text-center py-12 text-sm text-[var(--muted-foreground)]">
          Loading user records...
        </Card>
      ) : (
        <div className="grid gap-2.5">
          {users.map((u) => {
            const isSelf = u.id === currentUser?.id;
            return (
              <Card key={u.id} className="flex items-center justify-between p-4">
                <div className="flex items-center gap-3">
                  <div className="size-10 rounded-xl bg-[var(--secondary)] flex items-center justify-center text-[var(--foreground)]">
                    <User className="size-5" />
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <h4 className="text-sm font-semibold text-[var(--foreground)]">
                        {u.email || u.display_name || "Student"}
                      </h4>
                      {isSelf && (
                        <span className="text-[10px] bg-[var(--primary)] text-[var(--primary-foreground)] px-2 py-0.5 rounded-full font-bold">
                          You
                        </span>
                      )}
                    </div>
                    <div className="flex gap-1.5 mt-1">
                      {(u.roles || ["student"]).map((role) => (
                        <Badge
                          key={role}
                          variant={
                            role === "admin" ? "danger" : role === "teacher" ? "warning" : "neutral"
                          }
                        >
                          {role}
                        </Badge>
                      ))}
                    </div>
                  </div>
                </div>

                <div>
                  {!isSelf && (
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => handleToggleRole(u.id, u.roles || [])}
                    >
                      <span>
                        {u.roles?.includes("teacher") ? "Revoke Teacher" : "Promote to Teacher"}
                      </span>
                    </Button>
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
