import React, { useState } from "react";
import { CheckCircle2, ArrowRight, XCircle, AlertCircle } from "lucide-react";
import { Card, Button, Badge } from "../../components/ui";
import { StreamingMarkdown } from "../tutor/StreamingMarkdown";
import { useToast } from "../../context/toast-context-def";
import { getFriendlyErrorMessage } from "../../lib/errors";
import type { QuizAttemptResponse, QuizQuestionItem } from "../../api/client";
import { trackAnalyticsEvent } from "../../lib/analytics";

export interface QuizTakeViewProps {
  quizId: string;
  topic: string;
  difficulty: string;
  questions: QuizQuestionItem[];
  onSubmit: (
    answers: { question_id: string; selected_index: number; topic?: string }[],
  ) => Promise<QuizAttemptResponse>;
  onClose: () => void;
}

export const QuizTakeView: React.FC<QuizTakeViewProps> = ({
  quizId,
  topic,
  difficulty,
  questions,
  onSubmit,
  onClose,
}) => {
  const toast = useToast();
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, number>>({});
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<QuizAttemptResponse | null>(null);

  const handleSelectOption = (questionId: string, optionIndex: number) => {
    if (result) return;
    setSelectedAnswers((prev) => ({ ...prev, [questionId]: optionIndex }));
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const payload = questions
        .filter((q) => selectedAnswers[q.id] !== undefined)
        .map((q) => ({
          question_id: q.id,
          selected_index: selectedAnswers[q.id],
          topic: q.topic || topic,
        }));
      const attempt = await onSubmit(payload);
      setResult(attempt);
      trackAnalyticsEvent("quiz_completed", {
        quiz_id: quizId,
        topic,
        difficulty,
        score: attempt.score,
        total_questions: attempt.total,
      });
      toast.success("Quiz graded!");
    } catch (err: unknown) {
      const msg = getFriendlyErrorMessage(err, "Could not submit quiz answers right now.");
      setError(msg);
      toast.error(msg);
    } finally {
      setSubmitting(false);
    }
  };

  const answeredCount = Object.keys(selectedAnswers).length;

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-primary uppercase tracking-wide">
              {topic}
            </span>
            <Badge variant="neutral" className="capitalize">
              {difficulty}
            </Badge>
          </div>
          <h2 className="text-xl font-bold font-serif text-foreground mt-0.5">
            Practice Assessment ({answeredCount}/{questions.length} answered)
          </h2>
        </div>
        <Button variant="outline" size="sm" onClick={onClose}>
          Back to Quizzes
        </Button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger"
        >
          <AlertCircle className="size-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result &&
        (() => {
          const correctCount =
            typeof result.answers?.correct_count === "number"
              ? result.answers.correct_count
              : result.total > 0
                ? Math.round((result.score / 100) * result.total)
                : 0;
          const percentage = Math.round(result.score);
          return (
            <Card className="p-6 text-center space-y-3 border-primary/30 bg-primary/5">
              <div className="size-14 rounded-full bg-success/15 text-success mx-auto flex items-center justify-center">
                <CheckCircle2 className="size-7" />
              </div>
              <h3 className="text-lg font-bold font-serif text-foreground">
                Score: {correctCount}/{result.total} ({percentage}%)
              </h3>
              <p className="text-xs text-foreground-muted">
                Graded and recorded ({percentage}%). Review the explanations below.
              </p>
              <div className="pt-1">
                <Button size="sm" onClick={onClose}>
                  Return to Quizzes
                </Button>
              </div>
            </Card>
          );
        })()}

      <div className="space-y-5">
        {questions.map((q, idx) => {
          const pickedIndex = selectedAnswers[q.id];
          const hasCorrect = typeof q.correct_index === "number";
          const isCorrect = result && hasCorrect && pickedIndex === q.correct_index;

          return (
            <Card key={q.id} className="p-5 sm:p-6 space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3 flex-1 min-w-0">
                  <span className="size-6 rounded-full bg-primary text-primary-foreground text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                    {idx + 1}
                  </span>
                  <div className="flex-1 min-w-0">
                    <StreamingMarkdown content={q.question} className="font-semibold [&_p]:mb-1" />
                  </div>
                </div>
                {result && hasCorrect && (
                  <span className="shrink-0">
                    {isCorrect ? (
                      <CheckCircle2 className="size-5 text-success" />
                    ) : (
                      <XCircle className="size-5 text-danger" />
                    )}
                  </span>
                )}
              </div>

              <div className="grid gap-2 pt-1">
                {q.options.map((opt, optIdx) => {
                  const isSelected = pickedIndex === optIdx;
                  const isRightAnswer = result && hasCorrect && q.correct_index === optIdx;
                  const isWrongSelected =
                    result && hasCorrect && isSelected && q.correct_index !== optIdx;

                  return (
                    <button
                      key={`${q.id}-${optIdx}`}
                      type="button"
                      disabled={Boolean(result)}
                      onClick={() => handleSelectOption(q.id, optIdx)}
                      className={`w-full text-left p-3.5 rounded-xl border text-sm font-medium transition-all cursor-pointer disabled:cursor-default ${
                        isRightAnswer
                          ? "bg-success/12 text-foreground border-success"
                          : isWrongSelected
                            ? "bg-danger/10 text-danger border-danger"
                            : isSelected
                              ? "bg-primary text-primary-foreground border-primary shadow-xs [&_.markdown-content]:text-primary-foreground"
                              : "bg-surface text-foreground border-border hover:bg-surface-muted"
                      }`}
                    >
                      <StreamingMarkdown content={opt} className="text-sm [&_p]:mb-0" />
                    </button>
                  );
                })}
              </div>

              {result && q.explanation && (
                <div className="rounded-xl bg-surface-muted/70 border border-border p-3.5 space-y-1">
                  <span className="block text-xs font-semibold text-foreground">Explanation</span>
                  <StreamingMarkdown content={q.explanation} className="text-xs sm:text-sm" />
                </div>
              )}
            </Card>
          );
        })}

        {!result && (
          <div className="flex justify-end pt-2">
            <Button onClick={handleSubmit} disabled={submitting || answeredCount === 0} size="lg">
              <span>{submitting ? "Grading..." : "Submit Answers"}</span>
              <ArrowRight className="size-4" />
            </Button>
          </div>
        )}
      </div>
    </div>
  );
};
