import React, { useState, useEffect } from "react";
import { useAuth } from "../context/useAuth";
import { Calendar, Plus, CheckCircle2, Circle } from "lucide-react";
import { Card } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { ENV } from "../config/env";

interface PlanItem {
  id: string;
  day: number;
  subject: string;
  topic: string;
  completed: boolean;
}

interface StudyPlan {
  id: string;
  title: string;
  items: PlanItem[];
  created_at: string;
}

export const PlannerPage: React.FC = () => {
  const { token } = useAuth();
  const [plans, setPlans] = useState<StudyPlan[]>([]);
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/study-plans`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setPlans(data as unknown as StudyPlan[]);
        }
      } catch (err) {
        console.error("Failed to load plans", err);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [token]);

  const handleGeneratePlan = async () => {
    setGenerating(true);
    try {
      await fetch(`${ENV.API_BASE_URL}/v1/study-plans/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          target_exam: "KCSE",
          days: 7,
        }),
      });
      const refreshed = await fetch(`${ENV.API_BASE_URL}/v1/study-plans`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (refreshed.ok) {
        const data = await refreshed.json();
        setPlans(data as unknown as StudyPlan[]);
      }
    } catch (err) {
      console.error("Failed to generate study plan", err);
    } finally {
      setGenerating(false);
    }
  };

  const handleToggle = async (planId: string, itemId: string) => {
    try {
      await fetch(`${ENV.API_BASE_URL}/v1/study-plans/${planId}/items/${itemId}/toggle`, {
        method: "PATCH",
        headers: { Authorization: `Bearer ${token}` },
      });
      setPlans((prev) =>
        prev.map((p) => {
          if (p.id !== planId) return p;
          return {
            ...p,
            items: p.items.map((it) =>
              it.id === itemId ? { ...it, completed: !it.completed } : it,
            ),
          };
        }),
      );
    } catch (err) {
      console.error("Failed to toggle item", err);
    }
  };

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-xl font-bold font-serif tracking-tight text-foreground">
            7-Day AI Revision Planner
          </h2>
          <p className="text-xs text-muted-foreground mt-0.5">
            Personalized revision schedule prioritizing weak assessment topics.
          </p>
        </div>
        <Button onClick={handleGeneratePlan} disabled={generating}>
          <Plus className="size-4" />
          <span>{generating ? "Building Plan..." : "Generate 7-Day Plan"}</span>
        </Button>
      </div>

      {plans.length === 0 ? (
        <Card className="flex flex-col items-center justify-center py-16 text-center">
          <Calendar className="size-10 text-muted-foreground mb-2 stroke-1 opacity-50" />
          <p className="text-sm font-medium text-foreground">No active revision schedule</p>
          <p className="text-xs text-muted-foreground mt-0.5">
            Click generate above to map out a targeted 7-day study plan.
          </p>
        </Card>
      ) : (
        <div className="space-y-4">
          {plans.map((p) => (
            <Card key={p.id} className="p-6 space-y-4">
              <div className="flex items-center justify-between border-b border-border pb-3">
                <h3 className="text-base font-semibold text-foreground">{p.title}</h3>
                <span className="text-xs text-muted-foreground">7-Day Pace</span>
              </div>
              <div className="grid gap-2">
                {(p.items || []).map((it) => (
                  <div
                    key={it.id}
                    onClick={() => handleToggle(p.id, it.id)}
                    className={`flex items-center gap-3 p-3.5 rounded-xl border transition-all cursor-pointer ${
                      it.completed
                        ? "bg-emerald-50/50 dark:bg-emerald-950/20 border-emerald-200/80 dark:border-emerald-800/80 text-emerald-900 dark:text-emerald-300"
                        : "bg-(--secondary)/60 border-border hover:bg-card text-foreground"
                    }`}
                  >
                    {it.completed ? (
                      <CheckCircle2 className="size-5 text-emerald-600 dark:text-emerald-400 shrink-0" />
                    ) : (
                      <Circle className="size-5 text-muted-foreground shrink-0" />
                    )}
                    <div className="flex-1 text-sm">
                      <span className="font-semibold text-xs tracking-wide uppercase mr-2 text-muted-foreground">
                        Day {it.day} • {it.subject}:
                      </span>
                      <span className={it.completed ? "line-through opacity-75" : "font-medium"}>
                        {it.topic}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
};
