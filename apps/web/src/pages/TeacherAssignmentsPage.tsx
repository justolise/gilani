import React, { useCallback, useEffect, useMemo, useState } from "react";
import { AlertCircle, BookOpen, CheckCircle2, Clock3, Mail, RefreshCw, Search, UserRound } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type {
  TeacherAssignmentItem,
  TeacherLearnerProgressResponse,
  TeacherSchoolRosterItem,
} from "../api/client";

type AssignmentFilter = "all" | "pending" | "active" | "declined" | "revoked";

function badgeVariant(status: string): "success" | "warning" | "danger" | "info" {
  if (status === "active") return "success";
  if (status === "pending") return "warning";
  if (status === "revoked" || status === "declined") return "danger";
  return "info";
}

export const TeacherAssignmentsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [assignments, setAssignments] = useState<TeacherAssignmentItem[]>([]);
  const [studentEmail, setStudentEmail] = useState("");
  const [schoolName, setSchoolName] = useState<string | null>(null);
  const [schoolRoster, setSchoolRoster] = useState<TeacherSchoolRosterItem[] | null>(null);
  const [rosterSearch, setRosterSearch] = useState("");
  const [rosterBusyId, setRosterBusyId] = useState<string | null>(null);
  const [filter, setFilter] = useState<AssignmentFilter>("all");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [progressByStudent, setProgressByStudent] = useState<
    Record<string, TeacherLearnerProgressResponse>
  >({});
  const [progressOpenId, setProgressOpenId] = useState<string | null>(null);
  const [progressLoadingId, setProgressLoadingId] = useState<string | null>(null);

  const load = useCallback(
    () => api.listTeacherAssignments({ status: filter, limit: 100 }),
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
      setError(getFriendlyErrorMessage(err, "Could not load your learner relationships."));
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
        setError(getFriendlyErrorMessage(err, "Could not load your learner relationships."));
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [applyResult, load]);

  useEffect(() => {
    let active = true;
    void api
      .listTeacherSchoolRoster({ limit: 100 })
      .then((result) => {
        if (!active) return;
        setSchoolName(result.school_name);
        setSchoolRoster(result.students);
      })
      .catch(() => {
        if (active) setSchoolRoster(null);
      });
    return () => {
      active = false;
    };
  }, [api]);

  const filteredRoster = useMemo(() => {
    const query = rosterSearch.trim().toLowerCase();
    if (!query) return schoolRoster ?? [];
    return (schoolRoster ?? []).filter((student) =>
      [student.display_name, student.grade_level, student.curriculum]
        .filter(Boolean)
        .some((value) => value?.toLowerCase().includes(query)),
    );
  }, [rosterSearch, schoolRoster]);

  const requestRosterStudent = async (student: TeacherSchoolRosterItem) => {
    setRosterBusyId(student.student_id);
    setError(null);
    try {
      await api.createTeacherAssignment({ student_id: student.student_id });
      toast.success("Relationship request sent. The student must accept it.");
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not request this student.");
      setError(message);
      toast.error(message);
    } finally {
      setRosterBusyId(null);
    }
  };

  const stats = useMemo(
    () => ({
      pending: assignments.filter((item) => item.status === "pending").length,
      active: assignments.filter((item) => item.status === "active").length,
      ended: assignments.filter((item) => item.status === "declined" || item.status === "revoked").length,
    }),
    [assignments],
  );

  const createRequest = async (event: React.FormEvent) => {
    event.preventDefault();
    const email = studentEmail.trim();
    if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
      setError("Enter a valid student email address.");
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await api.createTeacherAssignment({ student_email: email });
      setStudentEmail("");
      toast.success("Teacher relationship request sent. The student must accept it.");
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not send the teacher relationship request.");
      setError(message);
      toast.error(message);
    } finally {
      setSaving(false);
    }
  };

  const toggleProgress = async (studentId: string) => {
    if (progressOpenId === studentId) {
      setProgressOpenId(null);
      return;
    }

    setProgressOpenId(studentId);
    if (progressByStudent[studentId]) return;

    setProgressLoadingId(studentId);
    try {
      const progress = await api.getTeacherLearnerProgress(studentId);
      setProgressByStudent((current) => ({ ...current, [studentId]: progress }));
    } catch (err) {
      setProgressOpenId(null);
      const message = getFriendlyErrorMessage(
        err,
        "Could not load this learner's progress. Confirm the active relationship is still available.",
      );
      setError(message);
      toast.error(message);
    } finally {
      setProgressLoadingId(null);
    }
  };

  const revoke = async (assignment: TeacherAssignmentItem) => {
    setBusyId(assignment.id);
    setError(null);
    try {
      await api.revokeTeacherAssignment(assignment.id);
      toast.success(
        assignment.status === "pending"
          ? "The pending request was cancelled."
          : "The teacher relationship has ended.",
      );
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
    <div className="mx-auto max-w-5xl space-y-6">
      <header className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-end sm:justify-between">
        <div className="space-y-2">
          <div className="flex items-center gap-2 text-primary">
            <BookOpen className="size-5" />
            <span className="text-xs font-semibold uppercase tracking-wide">Teacher workspace</span>
          </div>
          <h1 className="text-2xl font-bold font-serif text-foreground sm:text-3xl">My Learners</h1>
          <p className="max-w-2xl text-sm text-foreground-muted">
            Request a learning relationship with a verified student. Students must accept before you can access their learning profile.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw className={`mr-2 size-4 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </header>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      <div className="grid gap-3 sm:grid-cols-3">
        <Card className="space-y-1">
          <p className="text-xs font-semibold uppercase text-foreground-muted">Active learners</p>
          <p className="text-3xl font-bold text-foreground">{stats.active}</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-semibold uppercase text-foreground-muted">Awaiting consent</p>
          <p className="text-3xl font-bold text-foreground">{stats.pending}</p>
        </Card>
        <Card className="space-y-1">
          <p className="text-xs font-semibold uppercase text-foreground-muted">Ended requests</p>
          <p className="text-3xl font-bold text-foreground">{stats.ended}</p>
        </Card>
      </div>

      <Card className="space-y-4">
        <div>
          <h2 className="font-semibold text-foreground">Request a student relationship</h2>
          <p className="mt-1 text-xs text-foreground-muted">
            Use the student's verified account email. GilaniAI checks your teacher approval and school scope before creating the request.
          </p>
        </div>
        <form onSubmit={createRequest} className="flex flex-col gap-2 sm:flex-row">
          <label className="relative flex-1">
            <Mail className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-foreground-muted" />
            <input
              type="email"
              required
              value={studentEmail}
              onChange={(event) => setStudentEmail(event.target.value)}
              placeholder="student@example.com"
              className="w-full rounded-lg border border-border bg-background py-2.5 pl-9 pr-3 text-sm text-foreground"
            />
          </label>
          <Button type="submit" disabled={saving || loading}>
            {saving ? "Sending…" : "Send request"}
          </Button>
        </form>
      </Card>

      {schoolRoster !== null ? (
        <Card className="space-y-4">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="font-semibold text-foreground">School student roster</h2>
              <p className="mt-1 text-xs text-foreground-muted">
                {schoolName ? `${schoolName} · ` : ""}{schoolRoster.length} active student memberships
              </p>
            </div>
            <label className="relative block w-full sm:max-w-xs">
              <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-foreground-muted" />
              <input
                value={rosterSearch}
                onChange={(event) => setRosterSearch(event.target.value)}
                placeholder="Search roster"
                className="w-full rounded-lg border border-border bg-background py-2 pl-9 pr-3 text-sm text-foreground"
              />
            </label>
          </div>
          {filteredRoster.length === 0 ? (
            <p className="text-sm text-foreground-muted">No active students match this search.</p>
          ) : (
            <div className="divide-y divide-border">
              {filteredRoster.map((student) => (
                <div key={student.student_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div>
                    <p className="font-medium text-foreground">{student.display_name}</p>
                    <p className="text-xs text-foreground-muted">
                      {[student.grade_level, student.curriculum].filter(Boolean).join(" · ") || "Student profile details not shared"}
                    </p>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={rosterBusyId === student.student_id || assignments.some(
                      (item) => item.student_id === student.student_id && ["pending", "active"].includes(item.status),
                    )}
                    onClick={() => void requestRosterStudent(student)}
                  >
                    {rosterBusyId === student.student_id
                      ? "Sending…"
                      : assignments.some(
                          (item) => item.student_id === student.student_id && item.status === "active",
                        )
                        ? "Connected"
                        : assignments.some(
                            (item) => item.student_id === student.student_id && item.status === "pending",
                          )
                          ? "Awaiting consent"
                          : "Request relationship"}
                  </Button>
                </div>
              ))}
            </div>
          )}
          <p className="text-xs text-foreground-muted">
            The school roster shows limited school-directory details only. Learning activity remains unavailable until a student accepts your request.
          </p>
        </Card>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-foreground-muted">{assignments.length} relationships loaded</p>
        <select
          value={filter}
          onChange={(event) => setFilter(event.target.value as AssignmentFilter)}
          className="rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
        >
          <option value="all">All relationships</option>
          <option value="pending">Pending</option>
          <option value="active">Active learners</option>
          <option value="declined">Declined</option>
          <option value="revoked">Revoked</option>
        </select>
      </div>

      {loading ? (
        <Loader text="Loading learner relationships..." />
      ) : assignments.length === 0 ? (
        <Card className="py-10 text-center">
          <UserRound className="mx-auto size-8 text-foreground-muted" />
          <p className="mt-3 font-semibold text-foreground">No relationships found</p>
          <p className="mt-1 text-sm text-foreground-muted">
            Send a request to a student. Their profile becomes available after they accept.
          </p>
        </Card>
      ) : (
        <div className="space-y-3">
          {assignments.map((assignment) => (
            <Card key={assignment.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <h2 className="font-semibold text-foreground">
                    {assignment.student_display_name || "Student"}
                  </h2>
                  <p className="text-xs text-foreground-muted">
                    {assignment.student_grade_level || "Grade not shared"}
                    {assignment.student_curriculum ? ` · ${assignment.student_curriculum}` : ""}
                    {assignment.school_name ? ` · ${assignment.school_name}` : ""}
                  </p>
                </div>
                <Badge variant={badgeVariant(assignment.status)}>{assignment.status}</Badge>
              </div>
              {assignment.status === "pending" ? (
                <p className="flex items-center gap-2 text-xs text-warning">
                  <Clock3 className="size-4" />
                  Waiting for the student to accept this request.
                </p>
              ) : assignment.status === "active" ? (
                <p className="flex items-center gap-2 text-xs text-success">
                  <CheckCircle2 className="size-4" />
                  The student accepted. Their permitted learning profile is available.
                </p>
              ) : null}
              <p className="text-xs text-foreground-muted">
                Requested {new Date(assignment.created_at).toLocaleDateString()}
              </p>
              {assignment.status === "active" ? (
                <div className="space-y-3 border-t border-border pt-3">
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => void toggleProgress(assignment.student_id)}
                  >
                    {progressOpenId === assignment.student_id
                      ? "Hide learning progress"
                      : "View learning progress"}
                  </Button>
                  {progressOpenId === assignment.student_id ? (
                    <div className="space-y-3 rounded-xl border border-border bg-surface-muted/30 p-4">
                      {progressLoadingId === assignment.student_id ? (
                        <Loader text="Loading aggregate progress..." />
                      ) : progressByStudent[assignment.student_id] ? (
                        <>
                          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                            <div>
                              <p className="text-xs text-foreground-muted">Quiz attempts</p>
                              <p className="text-xl font-semibold text-foreground">
                                {progressByStudent[assignment.student_id].quiz_attempts}
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-foreground-muted">Average accuracy</p>
                              <p className="text-xl font-semibold text-foreground">
                                {progressByStudent[assignment.student_id].quiz_average_accuracy_percent.toFixed(1)}%
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-foreground-muted">Study tasks</p>
                              <p className="text-xl font-semibold text-foreground">
                                {progressByStudent[assignment.student_id].study_tasks_completed}/
                                {progressByStudent[assignment.student_id].study_tasks_total}
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-foreground-muted">Upcoming tasks</p>
                              <p className="text-xl font-semibold text-foreground">
                                {progressByStudent[assignment.student_id].upcoming_study_tasks}
                              </p>
                            </div>
                          </div>
                          <div className="space-y-1">
                            <div className="flex items-center justify-between text-xs text-foreground-muted">
                              <span>Study task completion</span>
                              <span>
                                {progressByStudent[assignment.student_id].study_tasks_completion_percent.toFixed(1)}%
                              </span>
                            </div>
                            <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
                              <div
                                className="h-full rounded-full bg-primary"
                                style={{
                                  width: `${progressByStudent[assignment.student_id].study_tasks_completion_percent}%`,
                                }}
                              />
                            </div>
                          </div>
                          <p className="text-xs text-foreground-muted">
                            Last recorded activity:{" "}
                            {progressByStudent[assignment.student_id].last_activity_at
                              ? new Date(
                                  progressByStudent[assignment.student_id].last_activity_at!,
                                ).toLocaleDateString()
                              : "No recorded activity"}
                          </p>
                          <p className="text-xs text-foreground-muted">
                            This view contains aggregate counts only. Quiz answers, study-plan text,
                            conversations, and notes are not shared.
                          </p>
                        </>
                      ) : null}
                    </div>
                  ) : null}
                </div>
              ) : null}
              {["pending", "active"].includes(assignment.status) ? (
                <div className="flex justify-end">
                  <Button
                    size="sm"
                    variant="outline"
                    disabled={busyId === assignment.id}
                    onClick={() => void revoke(assignment)}
                  >
                    {busyId === assignment.id ? "Saving…" : assignment.status === "pending" ? "Cancel request" : "End relationship"}
                  </Button>
                </div>
              ) : null}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
