import React, { useEffect, useState } from "react";
import { Mail, Newspaper, RefreshCw, AlertCircle, Star } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Badge, Button, EmptyState, Loader } from "../components/ui";
import type {
  AdminContactMessageItem,
  AdminFeedbackItem,
  AdminNewsletterSubscriberItem,
} from "../api/client";

import { getFriendlyErrorMessage } from "../lib/errors";
import { useToast } from "../context/toast-context-def";

type CommTab = "contact" | "newsletter" | "feedback";

export const AdminCommunicationsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<CommTab>("contact");
  const [messages, setMessages] = useState<AdminContactMessageItem[]>([]);
  const [subscribers, setSubscribers] = useState<AdminNewsletterSubscriberItem[]>([]);
  const [feedback, setFeedback] = useState<AdminFeedbackItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    const [msgRes, subRes, fbRes] = await Promise.allSettled([
      api.listAdminContactMessages(),
      api.listAdminNewsletterSubscribers(),
      api.listAdminFeedback(),
    ]);
    if (msgRes.status === "fulfilled") {
      setMessages(Array.isArray(msgRes.value) ? msgRes.value : []);
    }
    if (subRes.status === "fulfilled") {
      setSubscribers(Array.isArray(subRes.value) ? subRes.value : []);
    }
    if (fbRes.status === "fulfilled") {
      setFeedback(Array.isArray(fbRes.value) ? fbRes.value : []);
    }
    if (
      msgRes.status === "rejected" ||
      subRes.status === "rejected" ||
      fbRes.status === "rejected"
    ) {
      const msg = getFriendlyErrorMessage(
        msgRes.status === "rejected"
          ? msgRes.reason
          : subRes.status === "rejected"
            ? subRes.reason
            : fbRes.status === "rejected"
              ? fbRes.reason
              : null,
        "Some communication records could not be loaded.",
      );
      setError(msg);
      toast.error(msg);
    }
    setLoading(false);
  };

  useEffect(() => {
    let ignore = false;
    async function init() {
      const [msgRes, subRes, fbRes] = await Promise.allSettled([
        api.listAdminContactMessages(),
        api.listAdminNewsletterSubscribers(),
        api.listAdminFeedback(),
      ]);
      if (ignore) return;
      if (msgRes.status === "fulfilled") {
        setMessages(Array.isArray(msgRes.value) ? msgRes.value : []);
      }
      if (subRes.status === "fulfilled") {
        setSubscribers(Array.isArray(subRes.value) ? subRes.value : []);
      }
      if (fbRes.status === "fulfilled") {
        setFeedback(Array.isArray(fbRes.value) ? fbRes.value : []);
      }
      if (
        msgRes.status === "rejected" ||
        subRes.status === "rejected" ||
        fbRes.status === "rejected"
      ) {
        setError("Some communication records could not be loaded right now.");
      }
      setLoading(false);
    }
    init();
    return () => {
      ignore = true;
    };
  }, [api]);

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <Mail className="size-5 text-primary" />
            <span>Communications &amp; Subscribers</span>
          </h1>
          <p className="text-xs text-foreground-muted mt-1">
            Review inbound contact form submissions and newsletter opt-in records.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap items-center gap-1 rounded-xl border border-border bg-surface p-1">
            <button
              type="button"
              onClick={() => setTab("contact")}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                tab === "contact"
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              Contact ({messages.length})
            </button>
            <button
              type="button"
              onClick={() => setTab("newsletter")}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                tab === "newsletter"
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              Subscribers ({subscribers.length})
            </button>
            <button
              type="button"
              onClick={() => setTab("feedback")}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                tab === "feedback"
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              Feedback ({feedback.length})
            </button>
          </div>
          <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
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

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading communications..." />
        </Card>
      ) : tab === "contact" ? (
        messages.length === 0 ? (
          <EmptyState
            icon={<Mail className="size-6" />}
            title="No contact messages"
            description="Messages submitted from the public contact form will appear here."
          />
        ) : (
          <div className="grid gap-3">
            {messages.map((m) => (
              <Card key={m.id} className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="text-sm font-semibold text-foreground">{m.name}</span>{" "}
                    <span className="text-xs text-foreground-muted">({m.email})</span>
                  </div>
                  <span className="text-xs text-foreground-muted">
                    {new Date(m.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="text-sm text-foreground bg-surface-muted/60 rounded-xl border border-border p-3 whitespace-pre-wrap">
                  {m.message}
                </p>
              </Card>
            ))}
          </div>
        )
      ) : tab === "newsletter" ? (
        subscribers.length === 0 ? (
          <EmptyState
            icon={<Newspaper className="size-6" />}
            title="No newsletter subscribers"
            description="Newsletter opt-ins from the public site will appear here."
          />
        ) : (
          <Card className="divide-y divide-border p-0">
            {subscribers.map((s) => (
              <div key={s.id} className="flex items-center justify-between px-4 py-3 text-xs">
                <span className="font-medium text-foreground">{s.email}</span>
                <div className="flex items-center gap-3">
                  <Badge variant={s.subscribed ? "success" : "neutral"}>
                    {s.subscribed ? "Subscribed" : "Unsubscribed"}
                  </Badge>
                  <span className="text-foreground-muted">
                    {new Date(s.created_at).toLocaleDateString()}
                  </span>
                </div>
              </div>
            ))}
          </Card>
        )
      ) : feedback.length === 0 ? (
        <EmptyState
          icon={<Star className="size-6" />}
          title="No tutor feedback yet"
          description="Learner ratings and comments on AI tutor responses will appear here."
        />
      ) : (
        <div className="grid gap-3">
          {feedback.map((fb) => (
            <Card key={fb.id} className="space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Badge
                    variant={fb.rating >= 4 ? "success" : fb.rating >= 3 ? "warning" : "danger"}
                  >
                    {fb.rating} / 5
                  </Badge>
                  <span className="text-sm font-semibold text-foreground">
                    {fb.user_display_name || fb.user_email || fb.user_id}
                  </span>
                </div>
                <span className="text-xs text-foreground-muted">
                  {new Date(fb.created_at).toLocaleString()}
                </span>
              </div>
              {fb.comment && (
                <p className="text-sm text-foreground bg-surface-muted/60 rounded-xl border border-border p-3 whitespace-pre-wrap">
                  {fb.comment}
                </p>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
