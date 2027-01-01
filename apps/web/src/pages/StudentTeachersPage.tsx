import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, BookOpen, CheckCircle2, Clock3, GraduationCap, RefreshCw, XCircle } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { TeacherAssignmentItem } from "../api/client";

type AssignmentFilter = "all" | "pending" | "active" | "declined" | "revoked";

function badgeVariant(status: string): "success" | "warning" | "danger" | "info" {
  if (status === "active") return "success";
  if (status === "pending") return "warning";
  if (status === "declined" || status === "revoked") return "danger";
  return "info";
}

export const StudentTeachersPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [assignments, setAssignments] = useState<TeacherAssignmentItem[]>([]);
  const [filter, setFilter] = useState<AssignmentFilter>("all");
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    () => api.listStudentTeacherAssignments({ status: filter, limit: 100 }),
    [api, filter],
  );

  const applyResult = useCallback((items: TeacherAssignmentItem[]) => {
    setAssignments(items);
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await load();
      applyResult(result.items);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load your teacher relationships."));
    } finally {
      setLoading(false);
    }
  }, [applyResult, load]);

  useEffect(() => {
    let active = true;
    void load()
      .then((result) => {
        if (!active) return;
        applyResult(result.items);
        setError(null);
        setLoading(false);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setError(getFriendlyErrorMessage(err, "Could not load your teacher relationships."));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [applyResult, load]);

  const stats = useMemo(
    () => ({
      pending: assignments.filter((item) => item.status === "pending").length,
      active: assignments.filter((item) => item.status === "active").length,
    }),
    [assignments],
  );

  const respond = async (assignment: TeacherAssignmentItem, status: "active" | "declined") => {
    setBusyId(assignment.id);
    setError(null);
    try {
      await api.respondToTeacherAssignment(assignment.id, { status });
      toast.success(status === "active" ? "Teacher relationship accepted." : "Teacher request declined.");
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not update this teacher request.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  const endRelationship = async (assignment: TeacherAssignmentItem) => {
    setBusyId(assignment.id);
    setError(null);
    try {
      await api.endTeacherAssignment(assignment.id);
      toast.success("You ended this teacher relationship.");
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not end this teacher relationship.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <header className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-primary">
            <GraduationCap className="size-5" />
            <span className="text-xs font-semibold uppercase tracking-wide">Learning support</span>
          </div>
          <h1 className="text-2xl font-bold font-serif text-foreground sm:text-3xl">My Teachers</h1>
          <p className="max-w-2xl text-sm text-foreground-muted">
            Review teacher relationship requests. A teacher can access your permitted learning profile only after you accept.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw className={`mr-2 size-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </header>

      <Card className="border border-border bg-surface-muted/40">
        <p className="text-sm font-medium text-foreground">What an accepted teacher can see</p>
        <p className="mt-1 text-xs leading-relaxed text-foreground-muted">
          While your relationship is active, a teacher can view aggregate quiz accuracy, study-task
          completion and upcoming study tasks. They cannot read your AI chat messages or
          conversation content. You can end a relationship at any time.
        </p>
      </Card>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-2">
        <Card className="space-y-1">
          <p className="text-xs font-semibold uppercase text-foreground-muted">Pending requests</p>
          <p className="text-3xl font-bold text-foreground">{stats.pending}</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-semibold uppercase text-foreground-muted">Active teachers</p>
          <p className="text-3xl font-bold text-foreground">{stats.active}</p>
        </Card>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-foreground-muted">{assignments.length} relationships loaded</p>
        <select
          value={filter}
          onChange={(event) => setFilter(event.target.value as AssignmentFilter)}
          className="rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
        >
          <option value="all">All relationships</option>
          <option value="pending">Pending requests</option>
          <option value="active">Active teachers</option>
          <option value="declined">Declined</option>
          <option value="revoked">Ended</option>
        </select>
      </div>

      {loading ? (
        <Loader text="Loading teacher relationships..." />
      ) : assignments.length === 0 ? (
        <Card className="py-10 text-center">
          <BookOpen className="mx-auto size-8 text-foreground-muted" />
          <p className="mt-3 font-semibold text-foreground">No teacher relationships found</p>
          <p className="mt-1 text-sm text-foreground-muted">
            When a verified teacher requests a relationship, you can review it here.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {assignments.map((assignment) => (
            <Card key={assignment.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <h2 className="font-semibold text-foreground">
                    {assignment.teacher_display_name || "Verified teacher"}
                  </h2>
                  <p className="text-xs text-foreground-muted">
                    {assignment.teacher_subjects.join(", ") || "Subjects not available"}
                    {assignment.school_name ? ` · ${assignment.school_name}` : " · Independent teacher"}
                  </p>
                </div>
                <Badge variant={badgeVariant(assignment.status)}>{assignment.status}</Badge>
              </div>
              {assignment.teacher_professional_bio ? (
                <p className="whitespace-pre-wrap text-sm text-foreground-muted">
                  {assignment.teacher_professional_bio}
                </p>
              ) : null}
              {assignment.status === "pending" ? (
                <>
                  <p className="flex items-center gap-2 text-xs text-warning">
                    <Clock3 className="size-4" />
                    This teacher is requesting permission to support your learning.
                  </p>
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === assignment.id}
                      onClick={() => void respond(assignment, "declined")}
                    >
                      <XCircle className="mr-2 size-4" />
                      Decline
                    </Button>
                    <Button
                      size="sm"
                      disabled={busyId === assignment.id}
                      onClick={() => void respond(assignment, "active")}
                    >
                      <CheckCircle2 className="mr-2 size-4" />
                      {busyId === assignment.id ? "Saving…" : "Accept teacher"}
                    </Button>
                  </div>
                </>
              ) : assignment.status === "active" ? (
                <>
                  <p className="flex items-center gap-2 text-xs text-success">
                    <CheckCircle2 className="size-4" />
                    You accepted this teacher. They can now see the learning profile permitted by your relationship.
                  </p>
                  <div className="flex justify-end">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === assignment.id}
                      onClick={() => void endRelationship(assignment)}
                    >
                      {busyId === assignment.id ? "Saving…" : "End relationship"}
                    </Button>
                  </div>
                </>
              ) : null}
              <p className="text-xs text-foreground-muted">
                Requested {new Date(assignment.created_at).toLocaleDateString()}
              </p>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
