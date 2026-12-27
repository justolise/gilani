import React, { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { useAuth } from "../context/useAuth";
import { CheckSquare, Plus, ArrowRight, Trash2, AlertCircle, Search } from "lucide-react";
import { Card, Badge, Button, Input, EmptyState, Loader } from "../components/ui";
import { QuizTakeView } from "../features/quizzes/QuizTakeView";
import { useToast } from "../context/toast-context-def";
import { getFriendlyErrorMessage } from "../lib/errors";
import type { QuizFormOptionsResponse, QuizProgressResponse, QuizResponse } from "../api/client";

export const QuizzesPage: React.FC = () => {
  const { quizId } = useParams<{ quizId?: string }>();
  const navigate = useNavigate();
  const { api, isQuotaExhausted } = useAuth();
  const quizQuotaReached = isQuotaExhausted("quizzes");
  const toast = useToast();

  const [quizzes, setQuizzes] = useState<QuizResponse[]>([]);
  const [activeQuiz, setActiveQuiz] = useState<QuizResponse | null>(null);
  const [options, setOptions] = useState<QuizFormOptionsResponse | null>(null);
  const [progress, setProgress] = useState<QuizProgressResponse | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [difficultyFilter, setDifficultyFilter] = useState("all");

  const [topic, setTopic] = useState("");
  const [difficulty, setDifficulty] = useState("mixed");
  const [questionCount, setQuestionCount] = useState(5);
  const [showAdvanced, setShowAdvanced] = useState(true);

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let ignore = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const filteredQuizzes = quizzes.filter((quiz) => {
    const matchesQuery = quiz.topic.toLowerCase().includes(searchQuery.trim().toLowerCase());
    const matchesDifficulty =
      difficultyFilter === "all" || quiz.difficulty.toLowerCase() === difficultyFilter;
    return matchesQuery && matchesDifficulty;
  });

  if (quizId) {
          const single = await api.getQuiz(quizId);
          if (!ignore) setActiveQuiz(single);
        } else {
          setActiveQuiz(null);
          const [listRes, optsRes, progressRes] = await Promise.allSettled([
            api.listQuizzes(50, 0),
            api.getQuizOptions(),
            api.getQuizProgress(),
          ]);
          if (ignore) return;
          if (listRes.status === "fulfilled" && listRes.value?.quizzes) {
            setQuizzes(listRes.value.quizzes);
          }
          if (optsRes.status === "fulfilled" && optsRes.value) {
            setOptions(optsRes.value);
          }
          if (progressRes.status === "fulfilled" && progressRes.value) {
            setProgress(progressRes.value);
          }
          const failed = [listRes, optsRes, progressRes].find((result) => result.status === "rejected");
          if (failed?.status === "rejected") {
            const msg = getFriendlyErrorMessage(
              failed.reason,
              "Some quiz information could not be loaded. You can retry or continue with the available data.",
            );
            setError(msg);
            toast.error(msg);
          }
        }
      } catch (err: unknown) {
        if (!ignore) {
          const msg = getFriendlyErrorMessage(err, "Unable to load quizzes right now.");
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
  }, [api, quizId, toast]);

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topic.trim() || quizQuotaReached) return;
    if (questionCount < 3) {
      setError("Choose at least 3 questions for a practice quiz.");
      return;
    }

    setGenerating(true);
    setError(null);
    try {
      const created = await api.generateQuiz({
        topic: topic.trim(),
        difficulty,
        question_count: questionCount,
      });
      setTopic("");
      setQuizzes((prev) => [created, ...prev]);
      toast.success("Quiz ready!");
      navigate(`/app/quizzes/${created.id}`);
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not generate quiz right now.");
      setError(msg);
      toast.error(msg);
    } finally {
      setGenerating(false);
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm("Delete this quiz? Its saved quiz set will be removed.")) return;
    setError(null);
    try {
      await api.deleteQuiz(id);
      setQuizzes((prev) => prev.filter((q) => q.id !== id));
      toast.success("Quiz deleted.");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not delete quiz.");
      setError(msg);
      toast.error(msg);
    }
  };

  if (quizId) {
    if (loading) {
      return (
        <div className="max-w-3xl mx-auto py-12">
          <Loader text="Loading quiz questions..." />
        </div>
      );
    }
    if (!activeQuiz) {
      return (
        <div className="max-w-3xl mx-auto space-y-4">
          <EmptyState
            icon={<AlertCircle className="size-6 text-danger" />}
            title="Quiz not found"
            description={error || "This quiz could not be loaded."}
            action={
              <Button variant="outline" size="sm" onClick={() => navigate("/app/quizzes")}>
                Return to Quizzes
              </Button>
            }
          />
        </div>
      );
    }

    return (
      <QuizTakeView
        topic={activeQuiz.topic}
        difficulty={activeQuiz.difficulty}
        questions={activeQuiz.questions || []}
        onCheck={(attemptId, questionId, selectedIndex) =>
          api.checkQuizAnswer(activeQuiz.id, {
            attempt_id: attemptId,
            question_id: questionId,
            selected_index: selectedIndex,
          })
        }
        onSubmit={(attemptId, answers) =>
          api.submitQuizAttempt(activeQuiz.id, { attempt_id: attemptId, answers })
        }
        onClose={() => navigate("/app/quizzes")}
      />
    );
  }

  return (
    <div className="app-page space-y-6 sm:space-y-8">
      <div className="app-page-header">
        <div>
          <p className="app-page-eyebrow">Practice &amp; progress</p>
          <h1 className="app-page-title text-xl sm:text-2xl font-bold font-serif tracking-tight text-foreground">
          Self-Assessment &amp; Practice Quizzes
        </h1>
        <p className="app-page-description text-xs text-foreground-muted mt-0.5">
            Curriculum-aligned practice tests with server-verified grading and explanations.
          </p>
        </div>
      </div>

      {quizQuotaReached && (
        <div
          role="alert"
          className="rounded-xl border border-warning/30 bg-warning/10 p-3.5 text-xs text-foreground"
        >
          You have used all your quiz generations for today. Your quiz quota resets at midnight EAT.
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

      {/* Generator Bar */}
      <Card className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-foreground">Create Practice Quiz</h2>
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="text-xs font-medium text-primary hover:underline cursor-pointer"
          >
            {showAdvanced ? "Hide options" : "Quiz options"}
          </button>
        </div>

        <form onSubmit={handleGenerate} className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-2">
            <div className="flex-1">
              <Input
                type="text"
                required
                placeholder="Enter topic (e.g. 'Quadratic Equations' or 'Organic Chemistry')..."
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                disabled={generating || quizQuotaReached}
              />
            </div>
            <Button type="submit" disabled={generating || quizQuotaReached || !topic.trim()}>
              <Plus className="size-4" />
              <span>{generating ? "Generating Quiz..." : "Generate Quiz"}</span>
            </Button>
          </div>

          {showAdvanced && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-border">
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">Difficulty</label>
                <select
                  value={difficulty}
                  onChange={(e) => setDifficulty(e.target.value)}
                  disabled={generating || quizQuotaReached}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                >
                  {(options?.difficulties || ["easy", "medium", "hard", "mixed"]).map((d) => (
                    <option key={d} value={d} className="capitalize">
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1.5">
                <label className="block text-xs font-semibold text-foreground">
                  Number of Questions (max {options?.max_questions ?? 15})
                </label>
                <input
                  type="number"
                  min={3}
                  max={options?.max_questions ?? 15}
                  value={questionCount}
                  onChange={(e) =>
                    setQuestionCount(
                      Math.min(
                        options?.max_questions ?? 15,
                        Math.max(3, Number(e.target.value) || 5),
                      ),
                    )
                  }
                  disabled={generating || quizQuotaReached}
                  className="w-full rounded-xl border border-border bg-surface px-3.5 py-2.5 text-sm text-foreground focus:outline-none focus:ring-2 focus:ring-primary/40 focus:border-primary"
                />
              </div>
            </div>
          )}
        </form>
      </Card>

      {progress && progress.attempts_count > 0 && (
        <Card className="space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-foreground">Your learning progress</h2>
            <p className="text-xs text-foreground-muted mt-1">
              A summary of your saved quiz attempts.
            </p>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="rounded-xl bg-surface-muted p-3">
              <p className="text-xs text-foreground-muted">Attempts</p>
              <p className="text-xl font-semibold text-foreground">{progress.attempts_count}</p>
            </div>
            <div className="rounded-xl bg-surface-muted p-3">
              <p className="text-xs text-foreground-muted">Average score</p>
              <p className="text-xl font-semibold text-foreground">
                {progress.average_score == null ? "—" : `${Math.round(progress.average_score)}%`}
              </p>
            </div>
            <div className="rounded-xl bg-surface-muted p-3">
              <p className="text-xs text-foreground-muted">Questions answered</p>
              <p className="text-xl font-semibold text-foreground">{progress.questions_answered}</p>
            </div>
            <div className="rounded-xl bg-surface-muted p-3">
              <p className="text-xs text-foreground-muted">Correct answers</p>
              <p className="text-xl font-semibold text-foreground">{progress.correct_answers}</p>
            </div>
          </div>
          {progress.topic_performance.some((item) => item.needs_review) && (
            <div className="space-y-2">
              <h3 className="text-xs font-semibold text-foreground">Topics to revisit</h3>
              <div className="flex flex-wrap gap-2">
                {progress.topic_performance.filter((item) => item.needs_review).slice(0, 6).map((item) => (
                  <Badge key={item.topic} variant="warning">
                    {item.topic} · {Math.round(item.accuracy)}%
                  </Badge>
                ))}
              </div>
            </div>
          )}
        </Card>
      )}

      {/* Quizzes Grid */}
      <div className="space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <h3 className="text-xs font-bold text-foreground-muted tracking-wide uppercase">
            Your Practice Quizzes ({filteredQuizzes.length} of {quizzes.length})
          </h3>
          <div className="flex flex-col sm:flex-row gap-2">
            <div className="relative flex-1">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 size-4 text-foreground-muted" />
              <Input
                type="search"
                aria-label="Search practice quizzes"
                placeholder="Search by topic"
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
              />
            </div>
            <select
              aria-label="Filter quizzes by difficulty"
              value={difficultyFilter}
              onChange={(event) => setDifficultyFilter(event.target.value)}
              className="rounded-xl border border-border bg-surface px-3 py-2 text-sm text-foreground"
            >
              <option value="all">All difficulties</option>
              {(options?.difficulties || ["easy", "medium", "hard", "mixed"]).map((difficulty) => (
                <option key={difficulty} value={difficulty}>{difficulty}</option>
              ))}
            </select>
          </div>
        </div>
        {loading ? (
          <Card className="py-12">
            <Loader text="Loading practice quizzes..." />
          </Card>
        ) : filteredQuizzes.length === 0 ? (
          <EmptyState
            icon={<CheckSquare className="size-6" />}
            title={quizzes.length === 0 ? "No quiz sets created yet" : "No matching quizzes"}
            description={
              quizzes.length === 0
                ? "Enter a topic above to generate a custom multiple-choice practice quiz."
                : "Try another topic search or difficulty filter."
            }
          />
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredQuizzes.map((q) => (
              <Card key={q.id} className="flex flex-col justify-between p-5 space-y-4">
                <div>
                  <div className="flex items-center justify-between gap-2 mb-2">
                    <Badge variant="info" className="capitalize">
                      <CheckSquare className="size-3" />
                      <span>{q.difficulty}</span>
                    </Badge>
                    <button
                      type="button"
                      onClick={() => handleDelete(q.id)}
                      aria-label={`Delete quiz ${q.topic}`}
                      className="p-1 rounded-lg text-foreground-muted hover:text-danger hover:bg-danger/10 transition-colors cursor-pointer"
                    >
                      <Trash2 className="size-3.5" />
                    </button>
                  </div>
                  <h4 className="text-base font-semibold text-foreground leading-snug">
                    {q.topic}
                  </h4>
                  <p className="text-xs text-foreground-muted mt-1">
                    {q.questions?.length ?? 0} Questions
                    {q.created_at ? ` • ${new Date(q.created_at).toLocaleDateString()}` : ""}
                  </p>
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  className="w-full justify-between"
                  onClick={() => navigate(`/app/quizzes/${q.id}`)}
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
