import React, { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Shield, CheckCircle2, Clock, ArrowLeft, AlertCircle, MessageSquare } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Badge, Button, EmptyState, Loader } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { MessageResponse, TeacherEscalationItem } from "../api/client";

type StatusFilter = "all" | "pending" | "in_review" | "reviewed";

const STATUS_BADGE: Record<
  TeacherEscalationItem["status"],
  { label: string; variant: "warning" | "info" | "success" | "neutral" }
> = {
  pending: { label: "Pending", variant: "warning" },
  in_review: { label: "In Review", variant: "info" },
  resolved: { label: "Reviewed", variant: "success" },
  closed: { label: "Closed", variant: "neutral" },
};

export const TeacherEscalationsPage: React.FC = () => {
  const { api } = useAuth();
  const { escalationId } = useParams<{ escalationId?: string }>();
  const navigate = useNavigate();
  const toast = useToast();

  const [escalations, setEscalations] = useState<TeacherEscalationItem[]>([]);
  const [filter, setFilter] = useState<StatusFilter>("all");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [resolutionNote, setResolutionNote] = useState("");
  const [refreshIndex, setRefreshIndex] = useState(0);
  const [messages, setMessages] = useState<MessageResponse[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(true);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const data = await api.listTeacherEscalations({
          status: filter === "all" ? undefined : filter,
          limit: 100,
        });
        if (!ignore) {
          setEscalations(Array.isArray(data) ? data : []);
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load escalation queue.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [api, filter, refreshIndex, toast]);

  const selected = escalationId
    ? escalations.find((item) => item.id === escalationId) || null
    : null;
  const selectedStatus = selected?.status;

  useEffect(() => {
    const currentEscalationId = escalationId ?? "";
    if (!currentEscalationId || !selectedStatus || selectedStatus === "pending") return;
    let ignore = false;
    async function loadMessages() {
      try {
        const result = await api.getTeacherEscalationMessages(currentEscalationId, { limit: 100 });
        if (!ignore) setMessages(result.messages);
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load the student conversation.");
          setError(msg);
          toast.error(msg);
        }
      } finally {
        if (!ignore) setMessagesLoading(false);
      }
    }
    void loadMessages();
    return () => {
      ignore = true;
    };
  }, [api, escalationId, refreshIndex, selectedStatus, toast]);

  const handleReview = async (
    id: string,
    status: "in_review" | "resolved" | "closed",
    note?: string,
  ) => {
    setSubmitting(true);
    setError(null);
    setFeedback(null);
    try {
      await api.reviewTeacherEscalation(id, {
        status,
        resolution_note: note?.trim() || undefined,
      });
      setResolutionNote("");
      const msg =
        status === "resolved"
          ? "Resolution submitted and delivered to the student."
          : status === "in_review"
            ? "Escalation marked as In Review."
            : "Escalation closed.";
      setFeedback(msg);
      toast.success(msg);
      setRefreshIndex((prev) => prev + 1);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update escalation.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  // Detail view when /teacher/escalations/:escalationId is active
  if (escalationId) {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="flex items-center justify-between gap-4 border-b border-border pb-4">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setResolutionNote("");
              setFeedback(null);
              navigate("/teacher/escalations");
            }}
            className="gap-1.5"
          >
            <ArrowLeft className="size-4" />
            <span>Back to Queue</span>
          </Button>
          {selected && (
            <Badge variant={STATUS_BADGE[selected.status]?.variant || "neutral"}>
              {STATUS_BADGE[selected.status]?.label || selected.status}
            </Badge>
          )}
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
            <Loader text="Loading escalation details..." />
          </Card>
        ) : !selected ? (
          <EmptyState
            icon={<Shield className="size-6" />}
            title="Escalation not found"
            description="This escalation may not be in the current filter or no longer exists."
            action={
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setFilter("all");
                  navigate("/teacher/escalations");
                }}
              >
                Return to All Escalations
              </Button>
            }
          />
        ) : (
          <Card className="space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-border pb-4">
              <div>
                <h1 className="text-lg font-bold font-serif text-foreground">
                  Review Request from {selected.student_display_name || "Student"}
                </h1>
                <p className="text-xs text-foreground-muted mt-0.5">
                  Session ID: <span className="font-mono">{selected.conversation_id}</span> ·
                  Submitted {new Date(selected.created_at).toLocaleString()}
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">
                Student Question / Escalation Reason
              </p>
              <div className="rounded-xl border border-border bg-surface-muted/60 p-4 text-sm text-foreground leading-relaxed whitespace-pre-wrap">
                {selected.reason || "Student requested instructor guidance on this study session."}
              </div>
            </div>

            {selected.status === "pending" ? (
              <div className="space-y-3 rounded-xl border border-warning/30 bg-warning/5 p-4">
                <p className="text-sm text-foreground">
                  Claim this escalation before opening the private conversation. Once claimed, only you and administrators can review its messages.
                </p>
                <div className="flex justify-end">
                  <Button
                    size="sm"
                    disabled={submitting}
                    onClick={() => handleReview(selected.id, "in_review")}
                  >
                    {submitting ? "Claiming…" : "Claim and view conversation"}
                  </Button>
                </div>
              </div>
            ) : (
              <div className="space-y-3 border-t border-border pt-5">
                <div className="flex items-center justify-between gap-3">
                  <div>
                    <h2 className="text-sm font-semibold text-foreground">Conversation history</h2>
                    <p className="text-xs text-foreground-muted">
                      Review the actual student and tutor messages before writing guidance.
                    </p>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={messagesLoading}
                    onClick={() => setRefreshIndex((prev) => prev + 1)}
                  >
                    Refresh
                  </Button>
                </div>
                {messagesLoading ? (
                  <Loader text="Loading conversation..." />
                ) : messages.length === 0 ? (
                  <p className="rounded-xl border border-border bg-surface-muted/60 p-4 text-sm text-foreground-muted">
                    No conversation messages are available for this escalation.
                  </p>
                ) : (
                  <div className="max-h-[32rem] space-y-3 overflow-y-auto rounded-xl border border-border bg-surface-muted/30 p-3">
                    {messages.map((message) => (
                      <div key={message.id} className="rounded-lg border border-border bg-surface p-3">
                        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-semibold uppercase tracking-wide text-foreground">
                            {message.role === "assistant"
                              ? "AI Tutor"
                              : message.role === "user"
                                ? "Student"
                                : message.role}
                          </span>
                          {message.created_at ? (
                            <span className="text-[11px] text-foreground-muted">
                              {new Date(message.created_at).toLocaleString()}
                            </span>
                          ) : null}
                        </div>
                        <p className="whitespace-pre-wrap text-sm leading-relaxed text-foreground">
                          {message.content}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {selected.resolved_at && (
              <p className="text-xs text-foreground-muted">
                Resolved on {new Date(selected.resolved_at).toLocaleString()}
              </p>
            )}

            {selected.status !== "resolved" && selected.status !== "closed" && selected.status !== "pending" && (
              <div className="space-y-4 border-t border-border pt-5">
                <div className="space-y-2">
                  <label
                    htmlFor="resolution-note"
                    className="block text-xs font-semibold text-foreground"
                  >
                    Guidance &amp; Resolution Note
                  </label>
                  <textarea
                    id="resolution-note"
                    rows={5}
                    placeholder="Write a clear, syllabus-aligned explanation for the student. Submitting a resolution injects your response into their tutor thread and sends a notification."
                    value={resolutionNote}
                    onChange={(e) => setResolutionNote(e.target.value)}
                    className="w-full rounded-xl border border-border bg-surface p-3.5 text-sm text-foreground placeholder:text-foreground-muted/60 focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                  />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2">
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={submitting}
                      onClick={() => handleReview(selected.id, "closed")}
                    >
                      Close
                    </Button>
                  </div>

                  <Button
                    variant="primary"
                    size="sm"
                    disabled={submitting || !resolutionNote.trim()}
                    onClick={() => handleReview(selected.id, "resolved", resolutionNote)}
                  >
                    {submitting ? "Submitting…" : "Submit Resolution"}
                  </Button>
                </div>
              </div>
            )}
          </Card>
        )}
      </div>
    );
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <Shield className="size-5 text-warning" />
            <span>Teacher Review Queue</span>
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            Review academic questions escalated by learners and deliver verified guidance.
          </p>
        </div>

        {/* Filter Tabs */}
        <div className="flex flex-wrap items-center gap-1.5 rounded-xl border border-border bg-surface p-1">
          {(["all", "pending", "in_review", "reviewed"] as StatusFilter[]).map((tab) => (
            <button
              key={tab}
              type="button"
              onClick={() => setFilter(tab)}
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors cursor-pointer ${
                filter === tab
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              {tab === "all"
                ? "All"
                : tab === "pending"
                  ? "Pending"
                  : tab === "in_review"
                    ? "In Review"
                    : "Reviewed"}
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
          <Loader text="Loading escalation queue..." />
        </Card>
      ) : escalations.length === 0 ? (
        <EmptyState
          icon={<CheckCircle2 className="size-6" />}
          title="All Caught Up"
          description={
            filter === "all"
              ? "There are no student escalations in your queue right now."
              : `No escalations matching "${filter.replace("_", " ")}".`
          }
        />
      ) : (
        <div className="grid gap-3">
          {escalations.map((item) => {
            const badge = STATUS_BADGE[item.status] || {
              label: item.status,
              variant: "neutral" as const,
            };
            return (
              <Card key={item.id} className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <Badge variant={badge.variant}>
                      {item.status === "resolved" ? (
                        <CheckCircle2 className="size-3" />
                      ) : (
                        <Clock className="size-3" />
                      )}
                      <span>{badge.label}</span>
                    </Badge>
                    <span className="text-xs font-semibold text-foreground">
                      {item.student_display_name || "Student"}
                    </span>
                  </div>
                  <span className="text-xs text-foreground-muted">
                    {new Date(item.created_at).toLocaleDateString()} · Thread{" "}
                    <span className="font-mono">{item.conversation_id.slice(0, 8)}</span>
                  </span>
                </div>

                <p className="text-sm text-foreground leading-relaxed bg-surface-muted/60 p-3.5 rounded-xl border border-border">
                  {item.reason || "Student requested guidance on a study problem."}
                </p>

                <div className="flex items-center justify-end gap-2 pt-1">
                  {item.status === "pending" && (
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={submitting}
                      onClick={() => handleReview(item.id, "in_review")}
                    >
                      Claim Review
                    </Button>
                  )}
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => {
                      setResolutionNote("");
                      setFeedback(null);
                      navigate(`/teacher/escalations/${item.id}`);
                    }}
                    className="gap-1.5"
                  >
                    <MessageSquare className="size-3.5" />
                    <span>{item.status === "resolved" ? "View Details" : "Review & Resolve"}</span>
                  </Button>
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
};
