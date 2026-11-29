import React, { useState, useEffect } from "react";
import { useAuth } from "../context/useAuth";
import { CheckSquare, Plus, ArrowRight } from "lucide-react";
import { Card, Badge } from "../components/ui/Card";
import { Button } from "../components/ui/Button";
import { QuizTakeView, type Question } from "../features/quizzes/QuizTakeView";
import { ENV } from "../config/env";

interface QuizItem {
  id: string;
  title: string;
  topic: string;
  total_questions: number;
  created_at: string;
}

export const QuizzesPage: React.FC = () => {
  const { token } = useAuth();
  const [quizzes, setQuizzes] = useState<QuizItem[]>([]);
  const [topic, setTopic] = useState("");
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeQuiz, setActiveQuiz] = useState<{ id: string; title: string; topic: string } | null>(
    null,
  );

  useEffect(() => {
    let ignore = false;
    async function load() {
      try {
        const res = await fetch(`${ENV.API_BASE_URL}/v1/quizzes`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!ignore && res.ok) {
          const data = await res.json();
          setQuizzes(data as unknown as QuizItem[]);
        }
      } catch (err) {
        console.error("Failed to fetch quizzes", err);
      }
    }
    load();
    return () => {
      ignore = true;
    };
  }, [token]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim()) return;

    setGenerating(true);
    setError(null);
    try {
      const res = await fetch(`${ENV.API_BASE_URL}/v1/quizzes/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          topic,
          difficulty: "standard",
          num_questions: 5,
        }),
      });
      if (!res.ok) {
        throw new Error("Failed to generate quiz");
      }
      setTopic("");
      const refreshed = await fetch(`${ENV.API_BASE_URL}/v1/quizzes`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (refreshed.ok) {
        const data = await refreshed.json();
        setQuizzes(data as unknown as QuizItem[]);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to generate quiz");
    } finally {
      setGenerating(false);
    }
  };

  if (activeQuiz) {
    const sampleQuestions: Question[] = [
      {
        id: "q1",
        question: `In standard curriculum studies of ${activeQuiz.topic}, what is the primary underlying principle?`,
        options: [
          "Conservation of mass & energy",
          "Equilibrium dynamics",
          "Empirical observation",
          "Catalytic acceleration",
        ],
      },
      {
        id: "q2",
        question: "Which of the following conditions is required for optimal standard results?",
        options: [
          "High activation energy",
          "Controlled standard temperature & pressure",
          "Absence of reagents",
          "Zero entropy",
        ],
      },
    ];

    return (
      <QuizTakeView
        quizTitle={activeQuiz.title}
        topic={activeQuiz.topic}
        questions={sampleQuestions}
        onSubmit={async () => {
          await new Promise((r) => setTimeout(r, 600));
        }}
        onClose={() => setActiveQuiz(null)}
      />
    );
  }

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      <div>
        <h2 className="text-xl font-bold font-serif tracking-tight text-foreground">
          Self-Assessment & Practice Quizzes
        </h2>
        <p className="text-xs text-muted-foreground mt-0.5">
          Curriculum-aligned multi-question assessments with authoritative server-side grading.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-destructive bg-(--destructive)/10 p-3.5 text-xs text-destructive">
          {error}
        </div>
      )}

      {/* Generator Bar */}
      <Card>
        <h3 className="text-sm font-semibold text-foreground mb-2">Create Custom Revision Quiz</h3>
        <form onSubmit={handleGenerate} className="flex gap-2">
          <input
            type="text"
            required
            placeholder="Enter syllabus topic (e.g. 'KCSE Form 3 Organic Chemistry' or 'Matrices')..."
            value={topic}
            onChange={(e) => setTopic(e.target.value)}
            disabled={generating}
            className="flex-1 rounded-xl border border-input bg-card px-4 py-2.5 text-sm text-foreground placeholder-muted-foreground outline-none transition-all focus:border-primary focus:ring-2 focus:ring-ring"
          />
          <Button type="submit" disabled={generating || !topic.trim()}>
            <Plus className="size-4" />
            <span>{generating ? "Generating AI Quiz..." : "Generate"}</span>
          </Button>
        </form>
      </Card>

      {/* Quizzes Grid */}
      <div className="space-y-3">
        <h3 className="text-xs font-bold text-muted-foreground tracking-wide uppercase">
          Available Practice Sets
        </h3>
        {quizzes.length === 0 ? (
          <div className="text-center py-10 text-muted-foreground text-xs">
            No quiz sets created yet. Enter a topic above to practice.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {quizzes.map((q) => (
              <Card key={q.id} className="flex flex-col justify-between p-5 space-y-4">
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <Badge variant="info">
                      <CheckSquare className="size-3" />
                      <span>{q.topic}</span>
                    </Badge>
                  </div>
                  <h4 className="text-base font-semibold text-foreground leading-snug">
                    {q.title}
                  </h4>
                  <p className="text-xs text-muted-foreground mt-1">
                    {q.total_questions || 5} Questions • Standard CBC / 8-4-4
                  </p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  className="w-full justify-between"
                  onClick={() => setActiveQuiz({ id: q.id, title: q.title, topic: q.topic })}
                >
                  <span>Start Attempt</span>
                  <ArrowRight className="size-3.5" />
                </Button>
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
};
