export interface SharedQuizQuestion {
  question: string;
  options: string[];
  answerIndex: number | null;
  explanation: string;
}

export interface SharedQuizBlock {
  title: string;
  questions: SharedQuizQuestion[];
}

export interface SharedFlashcard {
  front: string;
  back: string;
}

export interface SharedFlashcardsBlock {
  title: string;
  cards: SharedFlashcard[];
}

function parseJson(value: string): unknown {
  try { return JSON.parse(value); } catch { return null; }
}

/** Normalize the quiz payload variants emitted by current and legacy AI prompts. */
export function parseSharedQuizBlock(source: string): SharedQuizBlock | null {
  const parsed = parseJson(source);
  const root = Array.isArray(parsed) ? { questions: parsed } : parsed;
  if (!root || typeof root !== "object") return null;
  const record = root as { title?: unknown; questions?: unknown };
  if (!Array.isArray(record.questions)) return null;
  const questions = record.questions.flatMap((item): SharedQuizQuestion[] => {
    if (!item || typeof item !== "object") return [];
    const question = item as { question?: unknown; options?: unknown; answer?: unknown; answerIndex?: unknown; explanation?: unknown };
    if (typeof question.question !== "string" || !Array.isArray(question.options)) return [];
    const options = question.options.filter((option): option is string => typeof option === "string");
    if (options.length < 2) return [];
    const answerValue = typeof question.answerIndex === "number" ? question.answerIndex : question.answer;
    const answerIndex = typeof answerValue === "number" && Number.isInteger(answerValue) &&
      answerValue >= 0 && answerValue < options.length ? answerValue : null;
    return [{
      question: question.question,
      options,
      answerIndex,
      explanation: typeof question.explanation === "string" ? question.explanation : "",
    }];
  });
  if (!questions.length) return null;
  return { title: typeof record.title === "string" ? record.title : "Practice Quiz", questions };
}

/** Normalize both array and { cards: [...] } flashcard payloads. */
export function parseSharedFlashcardsBlock(source: string): SharedFlashcardsBlock | null {
  const parsed = parseJson(source);
  const root = Array.isArray(parsed) ? { cards: parsed } : parsed;
  if (!root || typeof root !== "object") return null;
  const record = root as { title?: unknown; cards?: unknown };
  if (!Array.isArray(record.cards)) return null;
  const cards = record.cards.flatMap((item): SharedFlashcard[] => {
    if (!item || typeof item !== "object") return [];
    const card = item as { front?: unknown; back?: unknown };
    if (typeof card.front !== "string" || typeof card.back !== "string") return [];
    return [{ front: card.front, back: card.back }];
  });
  if (!cards.length) return null;
  return { title: typeof record.title === "string" ? record.title : "Flashcards", cards };
}
