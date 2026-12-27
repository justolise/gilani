import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { Bell, CheckCheck, Trash2, AlertCircle, ExternalLink } from "lucide-react";
import { Card, Badge, Button, EmptyState, Loader } from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { NotificationItem } from "../api/client";

export const NotificationsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const visibleItems = unreadOnly ? items.filter((item) => !item.read) : items;

  const loadNotifications = async () => {
    setError(null);
    try {
      const res = await api.listNotifications(50);
      setItems(res.items || []);
      setUnreadCount(res.unread_count ?? 0);
      window.dispatchEvent(new Event("gilani:notifications-updated"));
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Unable to load notifications.");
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
        const res = await api.listNotifications(50);
        if (!ignore && res) {
          setItems(res.items || []);
          setUnreadCount(res.unread_count ?? 0);
          window.dispatchEvent(new Event("gilani:notifications-updated"));
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load notifications.");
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
  }, [api, toast]);

  const handleMarkRead = async (id?: string) => {
    setBusy(true);
    setError(null);
    try {
      await api.markNotificationsRead(id ? [id] : undefined);
      await loadNotifications();
      if (!id) toast.success("All notifications marked as read.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not update notification status.");
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setError(null);
    try {
      await api.deleteNotification(id);
      window.dispatchEvent(new Event("gilani:notifications-updated"));
      setItems((prev) => {
        const target = prev.find((n) => n.id === id);
        if (target && !target.read) {
          setUnreadCount((c) => Math.max(0, c - 1));
        }
        return prev.filter((n) => n.id !== id);
      });
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not delete notification.");
      setError(msg);
      toast.error(msg);
    }
  };

  const handleClearAll = async () => {
    if (!window.confirm("Clear all notifications? This cannot be undone.")) return;
    setBusy(true);
    setError(null);
    try {
      await api.clearAllNotifications();
      setItems([]);
      setUnreadCount(0);
      window.dispatchEvent(new Event("gilani:notifications-updated"));
      toast.success("Notifications cleared.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not clear notifications.");
      setError(msg);
      toast.error(msg);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="app-page space-y-6 sm:space-y-8">
      <div className="app-page-header flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-5">
        <div>
          <p className="app-page-eyebrow">Your updates</p>
          <h1 className="app-page-title text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground flex items-center gap-2">
            <span>Notifications</span>
            {unreadCount > 0 && <Badge variant="warning">{unreadCount} unread</Badge>}
          </h1>
          <p className="app-page-description text-xs text-foreground-muted mt-1">
            Updates on teacher responses, study reminders, and account activity.
          </p>
        </div>
        {items.length > 0 && (
          <div className="flex flex-wrap items-center gap-2">
            {unreadCount > 0 && (
              <Button variant="outline" size="sm" onClick={() => handleMarkRead()} disabled={busy}>
                <CheckCheck className="size-3.5" />
                <span>Mark all read</span>
              </Button>
            )}
            <Button variant="ghost" size="sm" onClick={handleClearAll} disabled={busy}>
              <Trash2 className="size-3.5" />
              <span>Clear all</span>
            </Button>
          </div>
        )}
      </div>

      {items.length > 0 && (
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Notification filters"
        >
          <Button
            variant={!unreadOnly ? "primary" : "outline"}
            size="sm"
            onClick={() => setUnreadOnly(false)}
            aria-pressed={!unreadOnly}
            className="h-11"
          >
            All ({items.length})
          </Button>
          <Button
            variant={unreadOnly ? "primary" : "outline"}
            size="sm"
            onClick={() => setUnreadOnly(true)}
            aria-pressed={unreadOnly}
            className="h-11"
          >
            Unread ({unreadCount})
          </Button>
        </div>
      )}

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading notifications..." />
        </Card>
      ) : visibleItems.length === 0 ? (
        <EmptyState
          icon={<Bell className="size-6" />}
          title="No notifications"
          description={
            unreadOnly
              ? "You have no unread notifications."
              : "You are caught up. Updates about teacher reviews and study schedules will appear here."
          }
        />
      ) : (
        <div className="space-y-2.5">
          {visibleItems.map((item) => (
            <Card
              key={item.id}
              className={`p-4 flex flex-col sm:flex-row sm:items-start justify-between gap-3 ${
                !item.read ? "border-primary/35 bg-primary/4" : ""
              }`}
            >
              <div className="space-y-1 min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  {!item.read && <Badge variant="warning">New</Badge>}
                  <Badge variant="neutral" className="capitalize">
                    {item.type}
                  </Badge>
                  {item.created_at && (
                    <span className="text-[11px] text-foreground-muted">
                      {new Date(item.created_at).toLocaleString()}
                    </span>
                  )}
                </div>
                <h2 className="text-sm font-semibold text-foreground">{item.title}</h2>
                {item.message && (
                  <p className="text-xs text-foreground-muted leading-relaxed">{item.message}</p>
                )}
                {item.link && item.link.startsWith("/") && (
                  <Link
                    to={item.link}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline pt-1"
                  >
                    <span>Open details</span>
                    <ExternalLink className="size-3" />
                  </Link>
                )}
              </div>

              <div className="flex items-center gap-2 self-end sm:self-start shrink-0">
                {!item.read && (
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleMarkRead(item.id)}
                    disabled={busy}
                    className="h-11"
                  >
                    Mark read
                  </Button>
                )}
                <button
                  type="button"
                  onClick={() => handleDelete(item.id)}
                  aria-label={`Delete notification ${item.title}`}
                  className="inline-flex size-11 items-center justify-center rounded-lg text-foreground-muted hover:text-danger hover:bg-danger/10 transition-colors cursor-pointer focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
                >
                  <Trash2 className="size-4" />
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
