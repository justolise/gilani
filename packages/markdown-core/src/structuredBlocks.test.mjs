import assert from "node:assert/strict";
import test from "node:test";
import { parseSharedQuizBlock, parseSharedFlashcardsBlock } from "./structuredBlocks.ts";

test("normalizes legacy quiz arrays and current question objects", () => {
  const legacy = parseSharedQuizBlock(JSON.stringify([
    { question: "1 + 1?", options: ["1", "2"], answer: 1, explanation: "Addition." },
  ]));
  assert.equal(legacy?.questions[0].answerIndex, 1);
  assert.equal(legacy?.questions[0].explanation, "Addition.");

  const current = parseSharedQuizBlock(JSON.stringify({
    title: "Revision",
    questions: [{ question: "Capital?", options: ["Nairobi", "Mombasa"], answerIndex: 0 }],
  }));
  assert.equal(current?.title, "Revision");
  assert.equal(current?.questions[0].answerIndex, 0);
});

test("rejects malformed quiz items and out-of-range answers safely", () => {
  const parsed = parseSharedQuizBlock(JSON.stringify({
    questions: [
      { question: "Choose", options: ["A", "B"], answer: 5 },
      { question: "Bad", options: ["A"] },
      null,
    ],
  }));
  assert.equal(parsed?.questions.length, 1);
  assert.equal(parsed?.questions[0].answerIndex, null);
});

test("normalizes both flashcard array and object payloads", () => {
  assert.equal(parseSharedFlashcardsBlock(JSON.stringify([{ front: "Q", back: "A" }]))?.cards.length, 1);
  assert.equal(parseSharedFlashcardsBlock(JSON.stringify({ cards: [{ front: "Q", back: "A" }] }))?.cards[0].back, "A");
  assert.equal(parseSharedFlashcardsBlock("invalid"), null);
});
