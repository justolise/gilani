import React, { useState } from "react";
import { CheckCircle2, ArrowRight, XCircle, AlertCircle, Lightbulb } from "lucide-react";
import { Card, Button, Badge } from "../../components/ui";
import { StreamingMarkdown } from "../tutor/StreamingMarkdown";
import { useToast } from "../../context/toast-context-def";
import { getFriendlyErrorMessage } from "../../lib/errors";
import type {
  QuizAnswerFeedback,
  QuizAttemptResponse,
  QuizQuestionItem,
} from "../../api/client";
import { trackAnalyticsEvent } from "../../lib/analytics";

export interface QuizTakeViewProps {
  topic: string;
  difficulty: string;
  questions: QuizQuestionItem[];
  onCheck: (attemptId: string, questionId: string, selectedIndex: number) => Promise<QuizAnswerFeedback>;
  onSubmit: (
    attemptId: string,
    answers: { question_id: string; selected_index: number; topic?: string }[],
  ) => Promise<QuizAttemptResponse>;
  onClose: () => void;
}

export const QuizTakeView: React.FC<QuizTakeViewProps> = ({
  topic,
  difficulty,
  questions,
  onCheck,
  onSubmit,
  onClose,
}) => {
  const toast = useToast();
  const [attemptId, setAttemptId] = useState(() => crypto.randomUUID());
  const [selectedAnswers, setSelectedAnswers] = useState<Record<string, number>>({});
  const [feedback, setFeedback] = useState<Record<string, QuizAnswerFeedback>>({});
  const [currentIndex, setCurrentIndex] = useState(0);
  const [checking, setChecking] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<QuizAttemptResponse | null>(null);

  const currentQuestion = questions[currentIndex];
  const currentFeedback = currentQuestion ? feedback[currentQuestion.id] : undefined;
  const answeredCount = Object.keys(feedback).length;
  const progress = questions.length ? (answeredCount / questions.length) * 100 : 0;

  const handleSelectOption = async (questionId: string, optionIndex: number) => {
    if (checking || feedback[questionId] || result) return;
    setChecking(true);
    setError(null);
    try {
      const checked = await onCheck(attemptId, questionId, optionIndex);
      setSelectedAnswers((previous) => ({ ...previous, [questionId]: optionIndex }));
      setFeedback((previous) => ({ ...previous, [questionId]: checked }));
    } catch (err: unknown) {
      const message = getFriendlyErrorMessage(err, "Could not check this answer. Please try again.");
      setError(message);
      toast.error(message);
    } finally {
      setChecking(false);
    }
  };

  const handleFinish = async () => {
    setSubmitting(true);
    setError(null);
    try {
      const answers = questions.map((question) => ({
        question_id: question.id,
        selected_index: selectedAnswers[question.id],
        topic: question.topic || topic,
      }));
      const attempt = await onSubmit(attemptId, answers);
      setResult(attempt);
      trackAnalyticsEvent("quiz_completed");
      toast.success("Quiz completed. Your results are ready.");
    } catch (err: unknown) {
      const message = getFriendlyErrorMessage(err, "Could not submit quiz answers right now.");
      setError(message);
      toast.error(message);
    } finally {
      setSubmitting(false);
    }
  };

  const handleContinue = () => {
    if (currentIndex < questions.length - 1) {
      setCurrentIndex((index) => index + 1);
      setError(null);
    } else {
      void handleFinish();
    }
  };

  const handleRetake = () => {
    setAttemptId(crypto.randomUUID());
    setSelectedAnswers({});
    setFeedback({});
    setCurrentIndex(0);
    setError(null);
    setResult(null);
  };

  if (!questions.length) {
    return (
      <Card className="max-w-3xl mx-auto p-6 space-y-3">
        <h2 className="text-lg font-semibold text-foreground">No questions available</h2>
        <p className="text-sm text-foreground-muted">This quiz does not contain any questions.</p>
        <Button variant="outline" onClick={onClose}>Back to Quizzes</Button>
      </Card>
    );
  }

  const resultAnswers = result?.answers as
    | {
        correct_count?: number;
        weak_topics?: string[];
      }
    | undefined;
  const correctCount =
    typeof resultAnswers?.correct_count === "number"
      ? resultAnswers.correct_count
      : result?.total
        ? Math.round((result.score / 100) * result.total)
        : 0;
  const weakTopics = Array.isArray(resultAnswers?.weak_topics)
    ? resultAnswers.weak_topics.filter((topic): topic is string => typeof topic === "string")
    : [];

  return (
    <div className="max-w-3xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border pb-4">
        <div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs font-semibold text-primary uppercase tracking-wide">{topic}</span>
            <Badge variant="neutral" className="capitalize">{difficulty}</Badge>
          </div>
          <h2 className="text-xl font-bold font-serif text-foreground mt-1">
            {result ? "Assessment complete" : "Practice assessment"}
          </h2>
          <p className="text-xs text-foreground-muted mt-1">
            {result
              ? "Your answers have been graded and saved."
              : `Question ${currentIndex + 1} of ${questions.length} · ${answeredCount} answered`}
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={onClose}>Back to Quizzes</Button>
      </div>

      {!result && (
        <div className="space-y-2">
          <div className="h-2 overflow-hidden rounded-full bg-surface-muted">
            <div
              className="h-full rounded-full bg-primary transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
          <div className="flex justify-between text-[11px] text-foreground-muted">
            <span>Progress</span><span>{Math.round(progress)}%</span>
          </div>
        </div>
      )}

      {error && (
        <div role="alert" className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3.5 text-xs text-danger">
          <AlertCircle className="size-4 shrink-0" /><span>{error}</span>
        </div>
      )}

      {result ? (
        <div className="space-y-4">
          <Card className="p-6 sm:p-8 text-center space-y-4 border-primary/25">
            <div className="size-14 rounded-full bg-success/15 text-success mx-auto flex items-center justify-center">
              <CheckCircle2 className="size-7" />
            </div>
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-foreground-muted">Your result</p>
              <h3 className="text-3xl font-bold font-serif text-foreground mt-1">
                {correctCount}/{result.total}
              </h3>
              <p className="text-sm text-foreground-muted mt-1">{Math.round(result.score)}% accuracy</p>
              <p className="text-xs text-foreground-muted mt-2">
                Attempt {result.attempt_number} of {result.max_attempts}
              </p>
            </div>
            <p className="text-sm text-foreground-muted">
              {result.score >= 80
                ? "Excellent work. You have a strong grasp of this topic."
                : result.score >= 50
                  ? "Good effort. Review the explanations to strengthen your understanding."
                  : "Keep practising. Review each explanation and try another quiz."}
            </p>
            {weakTopics.length > 0 && (
              <div className="rounded-xl border border-warning/30 bg-warning/5 p-4 text-left">
                <h4 className="text-sm font-semibold text-foreground">Topics to review</h4>
                <div className="mt-2 flex flex-wrap gap-2">
                  {weakTopics.map((weakTopic) => (
                    <Badge key={weakTopic} variant="warning">{weakTopic}</Badge>
                  ))}
                </div>
              </div>
            )}
            <div className="flex flex-wrap justify-center gap-2">
              {result.attempt_number < result.max_attempts && (
                <Button onClick={handleRetake}>Retake Quiz</Button>
              )}
              <Button variant="outline" onClick={onClose}>Return to Quizzes</Button>
            </div>
          </Card>
          <Card className="p-5 sm:p-6 space-y-4">
            <div>
              <h3 className="text-base font-semibold text-foreground">Answer review</h3>
              <p className="text-xs text-foreground-muted mt-1">
                Review each response and its explanation before moving on.
              </p>
            </div>
            {questions.map((question, index) => {
              const answerFeedback = feedback[question.id];
              const selectedIndex = selectedAnswers[question.id];
              return (
                <div key={question.id} className="border-t border-border pt-4 first:border-0 first:pt-0 space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs font-semibold text-foreground-muted">
                      Question {index + 1}{question.topic ? ` · ${question.topic}` : ""}
                    </p>
                    <Badge variant={answerFeedback?.correct ? "success" : "danger"}>
                      {answerFeedback?.correct ? "Correct" : "Incorrect"}
                    </Badge>
                  </div>
                  <StreamingMarkdown content={question.question} contentKind="quiz" className="text-sm font-semibold" />
                  <p className="text-xs text-foreground-muted">
                    Your answer: {typeof selectedIndex === "number" ? question.options[selectedIndex] : "Not answered"}
                  </p>
                  {answerFeedback && (
                    <>
                      <p className="text-xs text-success">
                        Correct answer: {answerFeedback.correct_answer}
                      </p>
                      <StreamingMarkdown content={answerFeedback.explanation} contentKind="quiz" className="text-sm" />
                    </>
                  )}
                </div>
              );
            })}
          </Card>
        </div>
      ) : (
        <Card className="p-5 sm:p-7 space-y-5">
          <div className="flex items-start gap-3">
            <span className="size-8 rounded-xl bg-primary/10 text-primary font-bold text-sm flex items-center justify-center shrink-0">
              {currentIndex + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-foreground-muted mb-2">
                {currentQuestion.difficulty || difficulty} question
              </p>
              <StreamingMarkdown content={currentQuestion.question} contentKind="quiz" className="font-semibold text-base sm:text-lg [&_p]:mb-1" />
            </div>
          </div>

          <div className="grid gap-2.5">
            {currentQuestion.options.map((option, index) => {
              const isSelected = selectedAnswers[currentQuestion.id] === index;
              const isCorrectOption = currentFeedback?.correct_index === index;
              const isWrongSelection = Boolean(currentFeedback && isSelected && !currentFeedback.correct);
              const optionStyle = currentFeedback
                ? isCorrectOption
                  ? "border-success bg-success/10 text-foreground"
                  : isWrongSelection
                    ? "border-danger bg-danger/10 text-danger"
                    : "border-border bg-surface text-foreground opacity-65"
                : isSelected
                  ? "border-primary bg-primary/10 text-foreground"
                  : "border-border bg-surface text-foreground hover:border-primary/50 hover:bg-surface-muted";
              return (
                <button
                  key={`${currentQuestion.id}-${index}`}
                  type="button"
                  disabled={checking || Boolean(currentFeedback)}
                  aria-pressed={isSelected}
                  onClick={() => void handleSelectOption(currentQuestion.id, index)}
                  className={`w-full flex items-start gap-3 rounded-xl border p-3.5 text-left text-sm transition-all disabled:cursor-default ${optionStyle}`}
                >
                  <span className="size-6 rounded-lg border border-current/20 flex items-center justify-center text-[11px] font-bold shrink-0">
                    {String.fromCharCode(65 + index)}
                  </span>
                  <span className="flex-1 min-w-0"><StreamingMarkdown content={option} contentKind="quiz" className="text-sm [&_p]:mb-0" /></span>
                  {currentFeedback && isCorrectOption && <CheckCircle2 className="size-5 text-success shrink-0" />}
                  {currentFeedback && isWrongSelection && <XCircle className="size-5 text-danger shrink-0" />}
                </button>
              );
            })}
          </div>

          {checking && (
            <p role="status" className="text-xs text-foreground-muted">Checking your answer…</p>
          )}

          {currentFeedback && (
            <div
              role="status"
              aria-live="polite"
              className={`rounded-xl border p-4 space-y-3 ${currentFeedback.correct ? "border-success/30 bg-success/5" : "border-warning/30 bg-warning/5"}`}
            >
              <div className="flex items-center gap-2">
                {currentFeedback.correct
                  ? <CheckCircle2 className="size-5 text-success" />
                  : <XCircle className="size-5 text-danger" />}
                <h3 className="font-semibold text-sm text-foreground">
                  {currentFeedback.correct ? "Correct answer" : "Not quite — here's the correct answer"}
                </h3>
              </div>
              <div className="text-sm text-foreground">
                <span className="font-semibold">Correct answer: </span>
                <StreamingMarkdown content={currentFeedback.correct_answer} contentKind="quiz" className="inline [&_p]:inline" />
              </div>
              <div className="flex items-start gap-2">
                <Lightbulb className="size-4 text-primary shrink-0 mt-0.5" />
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-foreground mb-1">Why this is the answer</p>
                  <StreamingMarkdown content={currentFeedback.explanation} contentKind="quiz" className="text-sm" />
                </div>
              </div>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
            <Button
              variant="outline"
              onClick={() => setCurrentIndex((index) => Math.max(0, index - 1))}
              disabled={currentIndex === 0 || checking || submitting}
            >
              Previous
            </Button>
            <span className="text-xs text-foreground-muted">
              {currentFeedback ? "Answer recorded for this question" : "Choose one answer to continue"}
            </span>
            <Button onClick={handleContinue} disabled={!currentFeedback || checking || submitting} size="lg">
              <span>{submitting ? "Saving result…" : currentIndex === questions.length - 1 ? "Finish quiz" : "Next question"}</span>
              <ArrowRight className="size-4" />
            </Button>
          </div>
        </Card>
      )}
    </div>
  );
};
