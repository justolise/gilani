import React, { useEffect, useState } from "react";
import { GraduationCap, RefreshCw, AlertCircle, CheckCircle2, Clock } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Badge, Button, EmptyState, Loader, Modal, PaginationBar } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { AdminEscalationItem } from "../api/client";

type FilterTab = "all" | "pending" | "in_review" | "resolved";

const PAGE_SIZE = 20;

export const AdminEscalationsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState<AdminEscalationItem[]>([]);
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<FilterTab>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [reviewing, setReviewing] = useState<AdminEscalationItem | null>(null);
  const [note, setNote] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const loadEscalations = async (targetPage = page) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.listAdminEscalations({
        limit: PAGE_SIZE,
        offset: (targetPage - 1) * PAGE_SIZE,
      });
      setItems(Array.isArray(data) ? data : []);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load platform escalations.");
      setError(msg);
      toast.error(msg);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    let ignore = false;
    async function init() {
      try {
        const data = await api.listAdminEscalations({
          limit: PAGE_SIZE,
          offset: (page - 1) * PAGE_SIZE,
        });
        if (!ignore) setItems(Array.isArray(data) ? data : []);
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load platform escalations.");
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

  const handleResolve = async (status: "in_review" | "resolved" | "closed") => {
    if (!reviewing) return;
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await api.reviewTeacherEscalation(reviewing.id, {
        status,
        resolution_note: status === "resolved" ? note.trim() || undefined : undefined,
      });
      setNote("");
      const msg =
        status === "in_review"
          ? "Escalation claimed for review."
          : `Escalation marked as ${status}.`;
      if (status === "in_review") {
        setReviewing((current) => (current ? { ...current, status: "in_review" } : current));
      } else {
        setReviewing(null);
      }
      setFeedback(msg);
      toast.success(msg);
      await loadEscalations();
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update escalation.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const filtered = items.filter((item) => {
    if (filter === "all") return true;
    if (filter === "resolved") return item.status === "resolved" || item.status === "closed";
    return item.status === filter;
  });

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <GraduationCap className="size-5 text-warning" />
            <span>Platform Escalations</span>
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            Audit escalation statuses across all learners and resolve stalled tickets.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap items-center gap-1 rounded-xl border border-border bg-surface p-1">
            {(["all", "pending", "in_review", "resolved"] as FilterTab[]).map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setFilter(tab)}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold capitalize transition-colors cursor-pointer ${
                  filter === tab
                    ? "bg-primary text-primary-foreground"
                    : "text-foreground-muted hover:text-foreground"
                }`}
              >
                {tab.replace("_", " ")}
              </button>
            ))}
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => loadEscalations(page)}
            disabled={loading}
          >
            <RefreshCw className={`size-3.5 ${loading ? "animate-spin" : ""}`} />
          </Button>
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
          <Loader text="Loading escalations..." />
        </Card>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="size-6" />}
          title="No escalations in this view"
          description="There are no platform escalations matching your selected filter."
        />
      ) : (
        <>
          <div className="grid gap-3">
            {filtered.map((item) => (
              <Card key={item.id} className="space-y-3 min-w-0">
                <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                  <div className="flex flex-wrap items-center gap-2 min-w-0">
                    <Badge
                      variant={
                        item.status === "resolved"
                          ? "success"
                          : item.status === "in_review"
                            ? "info"
                            : item.status === "closed"
                              ? "neutral"
                              : "warning"
                      }
                    >
                      {item.status === "resolved" ? (
                        <CheckCircle2 className="size-3" />
                      ) : (
                        <Clock className="size-3" />
                      )}
                      <span className="capitalize">{item.status.replace("_", " ")}</span>
                    </Badge>
                    <span className="text-xs font-semibold text-foreground wrap-break-word">
                      {item.user_display_name || "Student"}
                    </span>
                  </div>
                  <span className="text-xs text-foreground-muted wrap-break-word">
                    {new Date(item.created_at).toLocaleString()} · Thread{" "}
                    <span className="font-mono">{item.conversation_id.slice(0, 8)}</span>
                  </span>
                </div>

                <p className="text-sm text-foreground bg-surface-muted/60 rounded-xl border border-border p-3 wrap-break-word">
                  {item.reason || "No escalation note provided."}
                </p>

                {item.status !== "resolved" && item.status !== "closed" && (
                  <div className="flex justify-end">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setReviewing(item);
                        setNote("");
                      }}
                    >
                      Review / Resolve
                    </Button>
                  </div>
                )}
              </Card>
            ))}
          </div>
          <PaginationBar
            page={page}
            pageSize={PAGE_SIZE}
            itemCount={items.length}
            loading={loading}
            onPageChange={(next) => setPage(next)}
          />
        </>
      )}

      <Modal
        isOpen={Boolean(reviewing)}
        onClose={() => setReviewing(null)}
        title="Admin Escalation Resolution"
        description={
          reviewing ? `Student: ${reviewing.user_display_name || reviewing.user_id}` : undefined
        }
      >
        <div className="space-y-4">
          <textarea
            rows={4}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="Required resolution guidance to post into the student's tutor thread..."
            className="w-full rounded-xl border border-border bg-surface p-3 text-xs text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
          />
          <div className="flex justify-end gap-2">
            {reviewing?.status === "open" || reviewing?.status === "pending" ? (
              <Button
                variant="primary"
                size="sm"
                disabled={submitting}
                onClick={() => handleResolve("in_review")}
              >
                {submitting ? "Starting…" : "Start Review"}
              </Button>
            ) : (
              <>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={submitting}
                  onClick={() => handleResolve("closed")}
                >
                  Close
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  disabled={submitting || !note.trim()}
                  onClick={() => handleResolve("resolved")}
                >
                  {submitting ? "Submitting…" : "Resolve with Note"}
                </Button>
              </>
            )}
          </div>
        </div>
      </Modal>
    </div>
  );
};
