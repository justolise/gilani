import React, { useState } from "react";
import { CheckCircle2, ArrowRight } from "lucide-react";
import { Card } from "../../components/ui/Card";
import { Button } from "../../components/ui/Button";

export interface Question {
  id: string;
  question: string;
  options: string[];
  explanation?: string;
}

export interface QuizTakeViewProps {
  quizTitle: string;
  topic: string;
  questions: Question[];
  onSubmit: (answers: Record<string, string>) => Promise<void>;
  onClose: () => void;
}

export const QuizTakeView: React.FC<QuizTakeViewProps> = ({
  quizTitle,
  topic,
  questions,
  onSubmit,
  onClose,
}) => {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [scoreResult, setScoreResult] = useState<{ score: number; total: number } | null>(null);

  const handleSelectOption = (questionId: string, option: string) => {
    if (scoreResult) return;
    setAnswers((prev) => ({ ...prev, [questionId]: option }));
  };

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      await onSubmit(answers);
      // Compute client preview score for immediate feedback
      setScoreResult({ score: Object.keys(answers).length, total: questions.length });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div className="flex items-center justify-between border-b border-[var(--border)] pb-4">
        <div>
          <span className="text-xs font-semibold text-[var(--primary)] uppercase tracking-wide">
            {topic}
          </span>
          <h2 className="text-xl font-bold font-serif text-[var(--foreground)] mt-0.5">
            {quizTitle}
          </h2>
        </div>
        <Button variant="outline" size="sm" onClick={onClose}>
          Exit Quiz
        </Button>
      </div>

      {scoreResult ? (
        <Card className="text-center py-10 space-y-4">
          <div className="size-16 rounded-full bg-emerald-50 dark:bg-emerald-950/40 text-emerald-600 mx-auto flex items-center justify-center">
            <CheckCircle2 className="size-8" />
          </div>
          <div>
            <h3 className="text-lg font-bold font-serif text-[var(--foreground)]">
              Assessment Submitted
            </h3>
            <p className="text-sm text-[var(--muted-foreground)] mt-1">
              Attempt recorded successfully on the server.
            </p>
          </div>
          <Button onClick={onClose}>Return to Quizzes</Button>
        </Card>
      ) : (
        <div className="space-y-6">
          {questions.map((q, idx) => (
            <Card key={q.id} className="p-6 space-y-4">
              <div className="flex items-start gap-3">
                <span className="size-6 rounded-full bg-[var(--primary)] text-[var(--primary-foreground)] text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                  {idx + 1}
                </span>
                <p className="text-base font-semibold text-[var(--foreground)]">{q.question}</p>
              </div>

              <div className="grid gap-2 pt-2">
                {q.options.map((opt) => {
                  const isSelected = answers[q.id] === opt;
                  return (
                    <button
                      key={opt}
                      type="button"
                      onClick={() => handleSelectOption(q.id, opt)}
                      className={`w-full text-left p-3.5 rounded-xl border text-sm font-medium transition-all cursor-pointer ${
                        isSelected
                          ? "bg-[var(--primary)] text-[var(--primary-foreground)] border-[var(--primary)] shadow-xs"
                          : "bg-[var(--card)] text-[var(--foreground)] border-[var(--border)] hover:bg-[var(--secondary)]"
                      }`}
                    >
                      {opt}
                    </button>
                  );
                })}
              </div>
            </Card>
          ))}

          <div className="flex justify-end pt-2">
            <Button
              onClick={handleSubmit}
              disabled={submitting || Object.keys(answers).length === 0}
              size="lg"
            >
              <span>{submitting ? "Grading..." : "Submit Answers"}</span>
              <ArrowRight className="size-4" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
