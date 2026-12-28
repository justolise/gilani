import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, RefreshCw, School, UserRound } from "lucide-react";
import { Badge, Button, Card, Loader } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { AdminStudentSchoolMembership } from "../api/client";

export const AdminSchoolMembershipsSection: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [status, setStatus] = useState("pending");
  const [items, setItems] = useState<AdminStudentSchoolMembership[]>([]);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await api.listAdminStudentSchoolMemberships({
        status: status === "all" ? undefined : status,
        limit: 100,
      });
      setItems(result.items);
    } catch (err) {
      setError(getFriendlyErrorMessage(err, "Could not load student school membership requests."));
    } finally {
      setLoading(false);
    }
  }, [api, status]);

  useEffect(() => {
    let active = true;

    const load = async () => {
      try {
        const result = await api.listAdminStudentSchoolMemberships({
          status: status === "all" ? undefined : status,
          limit: 100,
        });
        if (!active) return;
        setItems(result.items);
        setError(null);
      } catch (err) {
        if (!active) return;
        setError(
          getFriendlyErrorMessage(err, "Could not load student school membership requests."),
        );
      } finally {
        if (active) setLoading(false);
      }
    };

    void load();
    return () => {
      active = false;
    };
  }, [api, status]);

  const review = async (item: AdminStudentSchoolMembership, nextStatus: "active" | "rejected") => {
    const note = (notes[item.id] ?? "").trim();
    if (nextStatus === "rejected" && !note) {
      setError("Add a review note before rejecting a school membership request.");
      return;
    }
    setBusyId(item.id);
    setError(null);
    try {
      await api.reviewAdminStudentSchoolMembership(item.id, {
        status: nextStatus,
        ...(note ? { review_note: note } : {}),
      });
      toast.success(
        nextStatus === "active"
          ? "Student added to the school roster."
          : "School membership request rejected.",
      );
      await refresh();
    } catch (err) {
      const message = getFriendlyErrorMessage(err, "Could not review this membership request.");
      setError(message);
      toast.error(message);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-semibold text-foreground">Student school membership requests</h2>
          <p className="mt-1 text-xs text-foreground-muted">
            Approval adds a student to a verified school's roster. It does not grant a teacher access to learning activity.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={status}
            onChange={(event) => setStatus(event.target.value)}
            className="rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
          >
            <option value="pending">Pending review</option>
            <option value="active">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="revoked">Withdrawn</option>
            <option value="all">All statuses</option>
          </select>
          <Button variant="outline" size="sm" onClick={() => void refresh()} disabled={loading}>
            <RefreshCw className={`mr-2 size-4 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </div>

      {error ? (
        <div role="alert" className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
          <AlertCircle className="mt-0.5 size-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : null}

      {loading ? (
        <Loader text="Loading school membership requests..." />
      ) : items.length === 0 ? (
        <Card className="py-10 text-center">
          <School className="mx-auto size-8 text-foreground-muted" />
          <p className="mt-3 font-semibold text-foreground">No school membership requests</p>
          <p className="mt-1 text-sm text-foreground-muted">Requests matching this filter will appear here.</p>
        </Card>
      ) : (
        <div className="space-y-3">
          {items.map((item) => (
            <Card key={item.id} className="space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <h3 className="font-semibold text-foreground">{item.student_display_name}</h3>
                  <p className="text-xs text-foreground-muted">{item.student_email}</p>
                  <p className="flex items-center gap-1 text-xs text-foreground-muted">
                    <School className="size-3.5" /> {item.school_name}
                  </p>
                  <p className="flex items-center gap-1 text-xs text-foreground-muted">
                    <UserRound className="size-3.5" />
                    {[item.grade_level, item.curriculum].filter(Boolean).join(" · ") || "Student profile details unavailable"}
                  </p>
                </div>
                <Badge variant={item.status === "active" ? "success" : item.status === "pending" ? "warning" : "danger"}>
                  {item.status}
                </Badge>
              </div>
              {item.review_note ? (
                <p className="rounded-lg bg-background p-3 text-xs text-foreground-muted">
                  Previous review: {item.review_note}
                </p>
              ) : null}
              {item.status === "pending" ? (
                <>
                  <textarea
                    value={notes[item.id] ?? ""}
                    onChange={(event) => setNotes((current) => ({ ...current, [item.id]: event.target.value }))}
                    rows={2}
                    maxLength={1000}
                    placeholder="Administrator note (required for rejection)"
                    className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm text-foreground"
                  />
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId === item.id}
                      onClick={() => void review(item, "rejected")}
                    >
                      Reject
                    </Button>
                    <Button
                      size="sm"
                      disabled={busyId === item.id}
                      onClick={() => void review(item, "active")}
                    >
                      <CheckCircle2 className="mr-2 size-4" />
                      {busyId === item.id ? "Saving…" : "Approve membership"}
                    </Button>
                  </div>
                </>
              ) : null}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
