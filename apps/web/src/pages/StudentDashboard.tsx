import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  MessageSquare,
  BookOpen,
  FileText,
  Calendar,
  ArrowRight,
  Sparkles,
  Clock,
  CheckCircle2,
} from "lucide-react";
import { useAuth } from "../context/useAuth";
import { Card, Button, Badge } from "../components/ui";
import { ENV } from "../config/env";

export const StudentDashboard: React.FC = () => {
  const { user, token } = useAuth();
  const [recentThreads, setRecentThreads] = useState<
    { id: string; title: string; updated_at?: string }[]
  >([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let ignore = false;
    async function loadData() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/chat/threads`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setRecentThreads((data.threads || []).slice(0, 3));
        }
      } catch (err) {
        console.error("Failed to load dashboard threads", err);
      } finally {
        if (!ignore) setLoading(false);
      }
    }
    loadData();
    return () => {
      ignore = true;
    };
  }, [token]);

  return (
    <div className="max-w-5xl mx-auto space-y-8">
      {/* ─── A. Welcome & Learning Context ─────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold font-serif text-foreground tracking-tight">
            Welcome back{user?.display_name ? `, ${user.display_name}` : ""}
          </h1>
          <p className="text-xs sm:text-sm text-foreground-muted mt-1">
            Secondary School Curriculum Revision • Continuous Learning
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Badge variant="neutral">Form 4 Syllabus</Badge>
          <Badge variant="success">Active Session</Badge>
        </div>
      </div>

      {/* ─── C. Prominent AI Tutor Entry ───────────────────────────── */}
      <div className="relative overflow-hidden rounded-3xl bg-linear-to-br from-primary/15 via-surface to-surface border border-primary/20 p-6 sm:p-8 shadow-sm">
        <div className="max-w-xl space-y-4">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
            <Sparkles className="w-3.5 h-3.5" />
            <span>AI Curriculum Tutor</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-serif font-bold text-foreground leading-snug">
            Ready to tackle difficult concepts or review past questions?
          </h2>
          <p className="text-xs sm:text-sm text-foreground-muted">
            Ask any question across Mathematics, Chemistry, Biology, Physics, or English.
            Step-by-step Socratic explanations with formula rendering.
          </p>
          <div className="pt-2">
            <Link to="/app/chat">
              <Button variant="primary" size="lg" className="flex items-center gap-2 font-semibold">
                <span>Start Learning Session</span>
                <ArrowRight className="w-4 h-4" />
              </Button>
            </Link>
          </div>
        </div>
      </div>

      {/* ─── B & D. Learning Overview & Continue Studying ──────────── */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Continue Studying Card */}
        <Card className="md:col-span-2 space-y-4">
          <div className="flex items-center justify-between border-b border-border pb-3">
            <div className="flex items-center gap-2">
              <Clock className="w-4 h-4 text-primary" />
              <h3 className="text-sm font-semibold text-foreground">Recent Learning Sessions</h3>
            </div>
            <Link to="/app/chat" className="text-xs text-primary hover:underline font-medium">
              View all
            </Link>
          </div>

          {loading ? (
            <p className="text-xs text-foreground-muted py-6 text-center">
              Loading recent activity...
            </p>
          ) : recentThreads.length > 0 ? (
            <div className="space-y-2">
              {recentThreads.map((thread) => (
                <Link
                  key={thread.id}
                  to={`/app/chat?thread=${thread.id}`}
                  className="flex items-center justify-between p-3 rounded-xl bg-surface-muted/40 hover:bg-surface-muted transition-colors border border-border/50 group"
                >
                  <div className="flex items-center gap-3 truncate">
                    <MessageSquare className="w-4 h-4 text-foreground-muted group-hover:text-primary transition-colors shrink-0" />
                    <span className="text-xs font-medium text-foreground truncate">
                      {thread.title}
                    </span>
                  </div>
                  <ArrowRight className="w-3.5 h-3.5 text-foreground-muted group-hover:text-foreground shrink-0 ml-2" />
                </Link>
              ))}
            </div>
          ) : (
            <div className="py-6 text-center">
              <p className="text-xs text-foreground-muted">No recent chat sessions found.</p>
              <Link to="/app/chat" className="mt-2 inline-block">
                <Button variant="outline" size="sm">
                  Start your first session
                </Button>
              </Link>
            </div>
          )}
        </Card>

        {/* Study Quick Links */}
        <div className="space-y-4">
          <Card className="space-y-3">
            <h3 className="text-xs font-semibold text-foreground-muted uppercase tracking-wider">
              Study Tools
            </h3>
            <div className="space-y-2">
              <Link
                to="/app/notes"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <FileText className="w-4 h-4 text-primary" />
                  <span>My Notes & RAG</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>

              <Link
                to="/app/quizzes"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <BookOpen className="w-4 h-4 text-primary" />
                  <span>Curriculum Quizzes</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>

              <Link
                to="/app/planner"
                className="flex items-center justify-between p-2.5 rounded-xl hover:bg-surface-muted transition-colors text-xs font-medium text-foreground"
              >
                <div className="flex items-center gap-2.5">
                  <Calendar className="w-4 h-4 text-primary" />
                  <span>Revision Schedule</span>
                </div>
                <ArrowRight className="w-3.5 h-3.5 text-foreground-muted" />
              </Link>
            </div>
          </Card>

          {/* E. Suggested Learning Activity */}
          <div className="p-4 rounded-2xl bg-surface-muted/60 border border-border space-y-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-foreground">
              <CheckCircle2 className="w-4 h-4 text-success" />
              <span>Recommended Today</span>
            </div>
            <p className="text-xs text-foreground-muted">
              Complete your Form 4 Organic Chemistry revision quiz to benchmark progress.
            </p>
            <Link to="/app/quizzes" className="inline-block pt-1">
              <span className="text-xs font-semibold text-primary hover:underline">
                Start 5-question test &rarr;
              </span>
            </Link>
          </div>
        </div>
      </div>
    </div>
  );
};
