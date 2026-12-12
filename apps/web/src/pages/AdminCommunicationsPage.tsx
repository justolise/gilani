import React, { useEffect, useState } from "react";
import { Mail, Newspaper, RefreshCw, AlertCircle, Star, Send } from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Badge, Button, EmptyState, Input, Loader, PaginationBar } from "../components/ui";
import type {
  AdminBroadcastRequest,
  AdminContactMessageItem,
  AdminFeedbackItem,
  AdminNewsletterSubscriberItem,
} from "../api/client";

import { getFriendlyErrorMessage } from "../lib/errors";
import { useToast } from "../context/toast-context-def";

type CommTab = "contact" | "newsletter" | "feedback" | "broadcast";

const PAGE_SIZE = 20;

const formatFailureReasons = (reasons?: Record<string, number>) =>
  Object.entries(reasons ?? {})
    .map(([reason, count]) => reason.replaceAll("_", " ").toLowerCase() + " (" + count + ")")
    .join(", ");

export const AdminCommunicationsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<CommTab>("contact");
  const [messages, setMessages] = useState<AdminContactMessageItem[]>([]);
  const [subscribers, setSubscribers] = useState<AdminNewsletterSubscriberItem[]>([]);
  const [feedback, setFeedback] = useState<AdminFeedbackItem[]>([]);
  const [contactPage, setContactPage] = useState(1);
  const [subPage, setSubPage] = useState(1);
  const [fbPage, setFbPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Broadcast form state
  const [audience, setAudience] = useState<AdminBroadcastRequest["audience"]>("all_subscribed");
  const [broadcastTitle, setBroadcastTitle] = useState("");
  const [broadcastBody, setBroadcastBody] = useState("");
  const [broadcastLink, setBroadcastLink] = useState("");
  const [sendNewsletterEmail, setSendNewsletterEmail] = useState(true);
  const [sendPush, setSendPush] = useState(true);
  const [sendInApp, setSendInApp] = useState(true);
  const [sendingBroadcast, setSendingBroadcast] = useState(false);
  const [broadcastSuccess, setBroadcastSuccess] = useState<string | null>(null);

  const handleSendBroadcast = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!broadcastTitle.trim() || !broadcastBody.trim()) return;
    setSendingBroadcast(true);
    setError(null);
    setBroadcastSuccess(null);
    try {
      const res = await api.broadcastAdminNotification({
        audience,
        title: broadcastTitle.trim(),
        body: broadcastBody.trim(),
        link: broadcastLink.trim() || undefined,
        send_newsletter_email: sendNewsletterEmail,
        send_push: sendPush,
        send_in_app: sendInApp,
      });
      const msg = [
        sendNewsletterEmail
          ? "Newsletter emails: " + res.newsletter_emails_sent + " sent, " + res.newsletter_emails_failed + " failed"
          : null,
        sendPush ? "Push: " + res.push_sent + " delivered, " + res.push_failed + " failed" : null,
        sendInApp ? "In-app: " + res.in_app_created + " created" : null,
        res.newsletter_emails_failed > 0 && formatFailureReasons(res.newsletter_failure_reasons)
          ? "Email failure reasons: " + formatFailureReasons(res.newsletter_failure_reasons)
          : null,
        res.push_failed > 0 && formatFailureReasons(res.push_failure_reasons)
          ? "Push failure reasons: " + formatFailureReasons(res.push_failure_reasons)
          : null,
      ].filter(Boolean).join(" · ");
      setBroadcastSuccess(msg);
      toast.success(msg);
      setBroadcastTitle("");
      setBroadcastBody("");
      setBroadcastLink("");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to send broadcast message.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSendingBroadcast(false);
    }
  };

  const loadAll = async (cPage = contactPage, sPage = subPage, fPage = fbPage) => {
    setLoading(true);
    setError(null);
    const [msgRes, subRes, fbRes] = await Promise.allSettled([
      api.listAdminContactMessages({ limit: PAGE_SIZE, offset: (cPage - 1) * PAGE_SIZE }),
      api.listAdminNewsletterSubscribers({ limit: PAGE_SIZE, offset: (sPage - 1) * PAGE_SIZE }),
      api.listAdminFeedback({ limit: PAGE_SIZE, offset: (fPage - 1) * PAGE_SIZE }),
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
      setLoading(true);
      const [msgRes, subRes, fbRes] = await Promise.allSettled([
        api.listAdminContactMessages({ limit: PAGE_SIZE, offset: (contactPage - 1) * PAGE_SIZE }),
        api.listAdminNewsletterSubscribers({ limit: PAGE_SIZE, offset: (subPage - 1) * PAGE_SIZE }),
        api.listAdminFeedback({ limit: PAGE_SIZE, offset: (fbPage - 1) * PAGE_SIZE }),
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
  }, [api, contactPage, subPage, fbPage]);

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
            <button
              type="button"
              onClick={() => setTab("broadcast")}
              className={`rounded-lg px-3 py-1 text-xs font-semibold transition-colors cursor-pointer ${
                tab === "broadcast"
                  ? "bg-primary text-primary-foreground"
                  : "text-foreground-muted hover:text-foreground"
              }`}
            >
              Send Inbox Message
            </button>
          </div>
          <Button variant="outline" size="sm" onClick={() => loadAll()} disabled={loading}>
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
          <>
            <div className="grid gap-3">
              {messages.map((m) => (
                <Card key={m.id} className="space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                    <div className="min-w-0 wrap-break-word">
                      <span className="text-sm font-semibold text-foreground">{m.name}</span>{" "}
                      <span className="text-xs text-foreground-muted break-all">({m.email})</span>
                    </div>
                    <span className="text-xs text-foreground-muted shrink-0">
                      {new Date(m.created_at).toLocaleString()}
                    </span>
                  </div>
                  <p className="text-sm text-foreground bg-surface-muted/60 rounded-xl border border-border p-3 whitespace-pre-wrap wrap-break-word">
                    {m.message}
                  </p>
                </Card>
              ))}
            </div>
            <PaginationBar
              page={contactPage}
              pageSize={PAGE_SIZE}
              itemCount={messages.length}
              loading={loading}
              onPageChange={(next) => setContactPage(next)}
            />
          </>
        )
      ) : tab === "newsletter" ? (
        subscribers.length === 0 ? (
          <EmptyState
            icon={<Newspaper className="size-6" />}
            title="No newsletter subscribers"
            description="Newsletter opt-ins from the public site will appear here."
          />
        ) : (
          <>
            <Card className="divide-y divide-border p-0">
              {subscribers.map((s) => (
                <div
                  key={s.id}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs min-w-0"
                >
                  <span className="font-medium text-foreground break-all">{s.email}</span>
                  <div className="flex flex-wrap items-center gap-3 shrink-0">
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
            <PaginationBar
              page={subPage}
              pageSize={PAGE_SIZE}
              itemCount={subscribers.length}
              loading={loading}
              onPageChange={(next) => setSubPage(next)}
            />
          </>
        )
      ) : tab === "feedback" ? (
        feedback.length === 0 ? (
          <EmptyState
            icon={<Star className="size-6" />}
            title="No tutor feedback yet"
            description="Learner ratings and comments on AI tutor responses will appear here."
          />
        ) : (
          <>
            <div className="grid gap-3">
              {feedback.map((fb) => (
                <Card key={fb.id} className="space-y-2 min-w-0">
                  <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
                    <div className="flex flex-wrap items-center gap-2 min-w-0">
                      <Badge
                        variant={fb.rating >= 4 ? "success" : fb.rating >= 3 ? "warning" : "danger"}
                      >
                        {fb.rating} / 5
                      </Badge>
                      <span className="text-sm font-semibold text-foreground wrap-break-word">
                        {fb.user_display_name || fb.user_email || fb.user_id}
                      </span>
                    </div>
                    <span className="text-xs text-foreground-muted shrink-0">
                      {new Date(fb.created_at).toLocaleString()}
                    </span>
                  </div>
                  {fb.comment && (
                    <p className="text-sm text-foreground bg-surface-muted/60 rounded-xl border border-border p-3 whitespace-pre-wrap wrap-break-word">
                      {fb.comment}
                    </p>
                  )}
                </Card>
              ))}
            </div>
            <PaginationBar
              page={fbPage}
              pageSize={PAGE_SIZE}
              itemCount={feedback.length}
              loading={loading}
              onPageChange={(next) => setFbPage(next)}
            />
          </>
        )
      ) : (
        <Card className="space-y-4">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-foreground flex items-center gap-2">
              <Send className="size-4 text-primary" />
              <span>Send Newsletter &amp; Push Campaign</span>
            </h2>
            <p className="text-xs text-foreground-muted">
              Send a campaign to opted-in newsletter email addresses and app users who have enabled
              push notifications. Delivery results are reported separately for each channel.
            </p>
          </div>

          {broadcastSuccess && (
            <div
              role="status"
              className="rounded-xl border border-success/30 bg-success/10 px-4 py-3 text-xs font-medium text-success"
            >
              {broadcastSuccess}
            </div>
          )}

          <form onSubmit={handleSendBroadcast} className="space-y-4">
            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">Target Audience</label>
              <select
                value={audience}
                onChange={(e) => setAudience(e.target.value as AdminBroadcastRequest["audience"])}
                className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
              >
                <option value="all_subscribed">
                  All Subscribed Users (Notifications or Weekly Digest)
                </option>
                <option value="notifications">Notification Subscribers Only</option>
                <option value="weekly_digest">Weekly Digest Subscribers Only</option>
              </select>
            </div>

            <Input
              label="Message Title"
              placeholder="e.g. New KCSE Revision Materials Available"
              value={broadcastTitle}
              onChange={(e) => setBroadcastTitle(e.target.value)}
              maxLength={200}
              required
            />

            <div className="space-y-1.5">
              <label className="block text-xs font-semibold text-foreground">Message Body</label>
              <textarea
                rows={4}
                value={broadcastBody}
                onChange={(e) => setBroadcastBody(e.target.value)}
                placeholder="Write the message to deliver to subscribers' inboxes..."
                maxLength={4000}
                required
                className="w-full rounded-xl border border-border bg-surface p-3 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40"
              />
            </div>

            <Input
              label="Action Link (optional)"
              placeholder="/app/quizzes or https://gilaniai.site/resources"
              value={broadcastLink}
              onChange={(e) => setBroadcastLink(e.target.value)}
              maxLength={512}
            />

            <div className="space-y-3 rounded-xl border border-border bg-surface-muted/40 p-3">
              <label className="flex items-center gap-2 text-xs text-foreground-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={sendNewsletterEmail}
                  onChange={(e) => setSendNewsletterEmail(e.target.checked)}
                  className="h-4 w-4 rounded border-border accent-primary"
                />
                <span>Send email to the public newsletter subscriber list (opt-in addresses)</span>
              </label>
              <label className="flex items-center gap-2 text-xs text-foreground-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={sendPush}
                  onChange={(e) => setSendPush(e.target.checked)}
                  className="h-4 w-4 rounded border-border accent-primary"
                />
                <span>Send Web Push to users with an active push subscription</span>
              </label>
              <label className="flex items-center gap-2 text-xs text-foreground-muted cursor-pointer">
                <input
                  type="checkbox"
                  checked={sendInApp}
                  onChange={(e) => setSendInApp(e.target.checked)}
                  className="h-4 w-4 rounded border-border accent-primary"
                />
                <span>Create an in-app inbox notification for the selected audience</span>
              </label>
            </div>

            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                disabled={
                  sendingBroadcast ||
                  !broadcastTitle.trim() ||
                  !broadcastBody.trim() ||
                  (!sendNewsletterEmail && !sendPush && !sendInApp)
                }
                className="gap-1.5"
              >
                <Send className="size-3.5" />
                <span>{sendingBroadcast ? "Sending…" : "Send to Subscriber Inboxes"}</span>
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  );
};
