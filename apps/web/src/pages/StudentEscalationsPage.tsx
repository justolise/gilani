import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { GraduationCap, CheckCircle2, AlertCircle, Send, MessageSquare } from "lucide-react";
import { Card, Button, Input, Badge, Loader, EmptyState } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { EscalationResponse, ThreadResponse } from "../api/client";

export const StudentEscalationsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();

  const [threads, setThreads] = useState<ThreadResponse[]>([]);
  const [selectedThreadId, setSelectedThreadId] = useState("");
  const [teacherEmail, setTeacherEmail] = useState("");
  const [reason, setReason] = useState("");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [submittedEscalation, setSubmittedEscalation] = useState<EscalationResponse | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await api.listThreads();
        if (!ignore && res?.threads) {
          setThreads(res.threads);
          if (res.threads.length > 0) {
            setSelectedThreadId(res.threads[0].id);
          }
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load your study sessions.");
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
  }, [api, toast]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedThreadId) return;

    setSubmitting(true);
    setError(null);
    setSubmittedEscalation(null);

    try {
      let reviewerId: string | null = null;
      if (teacherEmail.trim()) {
        const teacher = await api.lookupTeacher(teacherEmail.trim());
        reviewerId = teacher.id;
      }

      const result = await api.escalateThread(selectedThreadId, {
        reason: reason.trim() || null,
        reviewer_id: reviewerId,
      });
      setSubmittedEscalation(result);
      toast.success(
        result.already_open
          ? "This session already has an open review request."
          : "Sent for teacher review.",
      );
      setReason("");
      setTeacherEmail("");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not submit teacher review request.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="border-b border-border pb-5">
        <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
          <GraduationCap className="size-6 text-primary" />
          <span>Teacher Review</span>
        </h1>
        <p className="text-xs text-foreground-muted mt-1">
          Submit a tutoring session for verification or extra explanation from a teacher.
        </p>
      </div>

      {/* Explanation Card */}
      <Card className="bg-surface-muted/40 space-y-2 p-5">
        <h2 className="text-sm font-semibold text-foreground">How Teacher Review Works</h2>
        <p className="text-xs text-foreground-muted leading-relaxed">
          When you request a review, only the selected conversation is shared with your assigned
          teacher or an authorized reviewer. Your personal notes, other conversations, and billing
          details remain private. You will be notified under{" "}
          <Link to="/app/notifications" className="text-primary font-semibold hover:underline">
            Notifications
          </Link>{" "}
          once the teacher replies.
        </p>
      </Card>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {submittedEscalation && (
        <Card className="border-success/30 bg-success/8 p-5 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-sm font-semibold text-success">
              <CheckCircle2 className="size-4 shrink-0" />
              <span>
                {submittedEscalation.already_open
                  ? "Review Request Already Open"
                  : "Teacher Review Requested"}
              </span>
            </div>
            <Badge variant="warning" className="capitalize">
              {submittedEscalation.status}
            </Badge>
          </div>
          <p className="text-xs text-foreground-muted">
            {submittedEscalation.already_open
              ? "This conversation already has an active review request in the teacher queue."
              : "Your conversation has been queued for teacher review."}
          </p>
          <Link
            to={`/app/chat/${submittedEscalation.conversation_id}`}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-primary hover:underline pt-1"
          >
            <MessageSquare className="size-3.5" />
            <span>Open conversation</span>
          </Link>
        </Card>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading your tutoring conversations..." />
        </Card>
      ) : threads.length === 0 ? (
        <EmptyState
          icon={<MessageSquare className="size-6" />}
          title="No tutoring sessions yet"
          description="Start a conversation with the AI Tutor first, then you can escalate a tricky question to a teacher."
          action={
            <Link to="/app/chat">
              <Button size="sm">Open AI Tutor</Button>
            </Link>
          }
        />
      ) : (
        <Card className="p-6">
          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">
                Select Study Conversation
              </label>
              <select
                value={selectedThreadId}
                onChange={(e) => setSelectedThreadId(e.target.value)}
                required
                className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
              >
                {threads.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title || "Untitled Study Session"}
                    {t.subject ? ` (${t.subject})` : ""}
                  </option>
                ))}
              </select>
            </div>

            <Input
              label="Teacher Email (optional)"
              type="email"
              placeholder="teacher@school.ac.ke"
              value={teacherEmail}
              onChange={(e) => setTeacherEmail(e.target.value)}
              helperText="Optionally enter a verified teacher's email to route this directly to them."
            />

            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">
                Question or Reason for Review
              </label>
              <textarea
                rows={3}
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder="Describe which step or concept needs teacher verification..."
                maxLength={500}
                className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground placeholder:text-foreground-muted focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
              />
            </div>

            <div className="flex justify-end pt-2">
              <Button type="submit" disabled={submitting || !selectedThreadId}>
                <Send className="size-4" />
                <span>{submitting ? "Submitting..." : "Submit for Teacher Review"}</span>
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
};
