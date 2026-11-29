import React, { useState, useEffect } from "react";
import { useAuth } from "../context/useAuth";
import { Shield, CheckCircle, Clock } from "lucide-react";
import { Card, Badge } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ENV } from "../config/env";

interface EscalationItem {
  id: string;
  thread_id: string;
  student_id: string;
  status: "pending" | "resolved";
  question_excerpt: string;
  created_at: string;
}

export const TeacherEscalationsPage: React.FC = () => {
  const { token } = useAuth();
  const [escalations, setEscalations] = useState<EscalationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [notes, setNotes] = useState("");
  const [refreshIndex, setRefreshIndex] = useState(0);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/teacher/escalations`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setEscalations(data as unknown as EscalationItem[]);
        }
      } catch (err) {
        console.error("Failed to fetch teacher escalations", err);
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [token, refreshIndex]);

  const handleResolve = async (id: string) => {
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/teacher/escalations/${id}/review`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          notes,
          status: "resolved",
        }),
      });
      if (res.ok) {
        setResolvingId(null);
        setNotes("");
        setRefreshIndex((prev) => prev + 1);
      }
    } catch (err) {
      console.error("Failed to resolve escalation", err);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold font-serif tracking-tight text-[var(--foreground)] flex items-center gap-2">
          <Shield className="size-5 text-amber-600 dark:text-amber-400" />
          Teacher Question Review Queue
        </h2>
        <p className="text-xs text-[var(--muted-foreground)] mt-0.5">
          Review difficult academic questions escalated by secondary school learners for expert
          human verification.
        </p>
      </div>

      {loading ? (
        <Card className="text-center py-12 text-sm text-[var(--muted-foreground)]">
          Loading escalation queue...
        </Card>
      ) : escalations.length === 0 ? (
        <Card className="text-center py-16 space-y-2">
          <CheckCircle className="size-10 text-emerald-600 mx-auto opacity-70" />
          <h3 className="text-sm font-semibold text-[var(--foreground)]">All Caught Up</h3>
          <p className="text-xs text-[var(--muted-foreground)]">
            There are no pending student escalations in the queue.
          </p>
        </Card>
      ) : (
        <div className="grid gap-3">
          {escalations.map((item) => (
            <Card key={item.id} className="p-5 space-y-3">
              <div className="flex items-center justify-between">
                <Badge variant={item.status === "resolved" ? "success" : "warning"}>
                  {item.status === "resolved" ? (
                    <CheckCircle className="size-3" />
                  ) : (
                    <Clock className="size-3" />
                  )}
                  <span className="capitalize">{item.status}</span>
                </Badge>
                <span className="text-xs text-[var(--muted-foreground)]">
                  Thread ID: {item.thread_id.slice(0, 8)}...
                </span>
              </div>

              <p className="text-sm font-medium text-[var(--foreground)] leading-relaxed bg-[var(--secondary)]/50 p-3 rounded-xl border border-[var(--border)]">
                "{item.question_excerpt || "Student requested guidance on complex problem."}"
              </p>

              {resolvingId === item.id ? (
                <div className="space-y-2 pt-2">
                  <textarea
                    rows={3}
                    placeholder="Provide guidance or correction note for the student..."
                    value={notes}
                    onChange={(e) => setNotes(e.target.value)}
                    className="w-full rounded-xl border border-[var(--input)] bg-[var(--card)] p-3 text-xs text-[var(--foreground)] outline-none"
                  />
                  <div className="flex gap-2 justify-end">
                    <Button variant="outline" size="sm" onClick={() => setResolvingId(null)}>
                      Cancel
                    </Button>
                    <Button
                      size="sm"
                      onClick={() => handleResolve(item.id)}
                      disabled={!notes.trim()}
                    >
                      Submit Resolution
                    </Button>
                  </div>
                </div>
              ) : (
                <div className="flex justify-end pt-1">
                  <Button variant="secondary" size="sm" onClick={() => setResolvingId(item.id)}>
                    <span>Resolve Guidance</span>
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
