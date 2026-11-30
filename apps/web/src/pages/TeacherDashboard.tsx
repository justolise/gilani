import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { GraduationCap, Clock, CheckCircle2, AlertCircle } from "lucide-react";
import { Card, Badge, Button } from "../components/ui";
import { useAuth } from "../context/useAuth";
import { ENV } from "../config/env";

export const TeacherDashboard: React.FC = () => {
  const { user, token } = useAuth();
  const [escalationsCount, setEscalationsCount] = useState(0);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let ignore = false;
    async function loadStats() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/teacher/escalations`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setEscalationsCount(Array.isArray(data) ? data.length : 0);
        }
      } catch (err) {
        console.error("Failed to load teacher stats", err);
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadStats();
    return () => {
      ignore = true;
    };
  }, [token]);

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            Teacher Operations Workspace
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            Student Escalation Queue & Subject Resolution Interface
          </p>
        </div>
        <Badge variant="warning">Instructor Authorized</Badge>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Pending Queue
            </span>
            <AlertCircle className="w-4 h-4 text-warning" />
          </div>
          <div className="text-3xl font-bold text-foreground">
            {loading ? "..." : escalationsCount}
          </div>
          <p className="text-xs text-foreground-muted">
            Student questions requiring instructor review
          </p>
          <div className="pt-2">
            <Link to="/teacher/escalations">
              <Button variant="primary" size="sm" className="w-full">
                Review Escalations Queue
              </Button>
            </Link>
          </div>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Resolution Time
            </span>
            <Clock className="w-4 h-4 text-primary" />
          </div>
          <div className="text-3xl font-bold text-foreground">&lt; 2 hrs</div>
          <p className="text-xs text-foreground-muted">Average turnaround for student queries</p>
        </Card>

        <Card className="space-y-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-foreground-muted uppercase">
              Assigned Instructor
            </span>
            <GraduationCap className="w-4 h-4 text-success" />
          </div>
          <div className="text-sm font-bold text-foreground truncate">
            {user?.email || "Instructor"}
          </div>
          <p className="text-xs text-foreground-muted">Verified curriculum reviewer credentials</p>
        </Card>
      </div>

      <Card className="space-y-4">
        <div className="flex items-center justify-between border-b border-border pb-3">
          <h3 className="text-sm font-semibold text-foreground">
            Teacher Responsibilities & Guidance
          </h3>
          <CheckCircle2 className="w-4 h-4 text-success" />
        </div>
        <ul className="text-xs text-foreground-muted space-y-2 list-disc list-inside leading-relaxed">
          <li>Review student flagged questions with pedagogical clarity and syllabus accuracy.</li>
          <li>Never share personal contact or sensitive identifying information.</li>
          <li>Escalations resolved are permanently archived with your instructor timestamp.</li>
        </ul>
      </Card>
    </div>
  );
};
