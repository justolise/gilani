import React, { useEffect, useState } from "react";
import { ClipboardList, RefreshCw, Search } from "lucide-react";
import { useAuth } from "../context/useAuth";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  Input,
  Loader,
  PaginationBar,
} from "../components/ui";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { AdminAuditLogItem } from "../api/client";

const PAGE_SIZE = 25;

export const AdminAuditLogsPage: React.FC = () => {
  const { api } = useAuth();
  const toast = useToast();
  const [items, setItems] = useState<AdminAuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [action, setAction] = useState("");
  const [actorId, setActorId] = useState("");
  const [subjectId, setSubjectId] = useState("");
  const [appliedFilters, setAppliedFilters] = useState({
    action: "",
    actor_id: "",
    subject_id: "",
  });
  const [loading, setLoading] = useState(true);
  const [refreshKey, setRefreshKey] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const response = await api.listAdminAuditLogs({
          ...appliedFilters,
          limit: PAGE_SIZE,
          offset: (page - 1) * PAGE_SIZE,
        });
        if (!ignore) {
          setItems(response.items);
          setTotal(response.total);
        }
      } catch (err: unknown) {
        if (!ignore) {
          const message = getFriendlyErrorMessage(err, "Unable to load audit events.");
          setError(message);
          toast.error(message);
        }
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    void load();
    return () => {
      ignore = true;
    };
  }, [api, appliedFilters, page, refreshKey, toast]);

  const applyFilters = (event: React.FormEvent) => {
    event.preventDefault();
    setPage(1);
    setAppliedFilters({
      action: action.trim(),
      actor_id: actorId.trim(),
      subject_id: subjectId.trim(),
    });
  };

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-foreground">Audit log</h1>
          <p className="mt-1 text-sm text-foreground-muted">
            Review privileged account and platform operations. Sensitive metadata is redacted.
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => setRefreshKey((current) => current + 1)}
          className="gap-2"
        >
          <RefreshCw className="size-3.5" />
          Refresh
        </Button>
      </div>

      <Card className="p-4">
        <form onSubmit={applyFilters} className="grid gap-3 md:grid-cols-4">
          <Input
            label="Action"
            value={action}
            onChange={(event) => setAction(event.target.value)}
            placeholder="admin.user.status_updated"
          />
          <Input
            label="Actor ID"
            value={actorId}
            onChange={(event) => setActorId(event.target.value)}
            placeholder="Administrator UUID"
          />
          <Input
            label="Subject ID"
            value={subjectId}
            onChange={(event) => setSubjectId(event.target.value)}
            placeholder="Affected user UUID"
          />
          <div className="flex items-end">
            <Button type="submit" className="w-full gap-2">
              <Search className="size-3.5" />
              Apply filters
            </Button>
          </div>
        </form>
      </Card>

      {error && (
        <div role="alert" className="rounded-xl border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      {loading ? (
        <Card className="py-12">
          <Loader text="Loading audit events..." />
        </Card>
      ) : items.length === 0 ? (
        <EmptyState
          icon={<ClipboardList className="size-6" />}
          title="No audit events found"
          description="Try clearing one or more filters."
        />
      ) : (
        <>
          <div className="space-y-3">
            {items.map((item) => (
              <Card key={item.id} className="space-y-3 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <Badge variant="info">{item.action}</Badge>
                  <span className="text-xs text-foreground-muted">
                    {new Date(item.created_at).toLocaleString()}
                  </span>
                </div>
                <div className="grid gap-2 text-xs sm:grid-cols-2">
                  <p className="break-all text-foreground-muted">
                    <span className="font-semibold text-foreground">Actor:</span>{" "}
                    {item.actor_id || "System"}
                  </p>
                  <p className="break-all text-foreground-muted">
                    <span className="font-semibold text-foreground">Subject:</span>{" "}
                    {item.subject_id || "—"}
                  </p>
                  {item.request_id && (
                    <p className="break-all text-foreground-muted sm:col-span-2">
                      <span className="font-semibold text-foreground">Request:</span> {item.request_id}
                    </p>
                  )}
                </div>
                {Object.keys(item.metadata).length > 0 && (
                  <details className="rounded-lg bg-surface-muted/60 p-3">
                    <summary className="cursor-pointer text-xs font-semibold text-foreground">
                      Safe event details
                    </summary>
                    <dl className="mt-2 grid gap-2 sm:grid-cols-2">
                      {Object.entries(item.metadata).map(([key, value]) => (
                        <div key={key} className="min-w-0">
                          <dt className="text-[10px] font-semibold uppercase text-foreground-muted">
                            {key.replaceAll("_", " ")}
                          </dt>
                          <dd className="break-words text-xs text-foreground">
                            {String(value)}
                          </dd>
                        </div>
                      ))}
                    </dl>
                  </details>
                )}
              </Card>
            ))}
          </div>
          <PaginationBar
            page={page}
            pageSize={PAGE_SIZE}
            itemCount={items.length}
            total={total}
            loading={loading}
            onPageChange={setPage}
          />
        </>
      )}
    </div>
  );
};
