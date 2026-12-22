import assert from "node:assert/strict";
import test from "node:test";
import { normalizeRateLimitStatus } from "../src/api/rate-limit-utils.mjs";

test("maps the backend flat quota response into mobile usage buckets", () => {
  assert.deepEqual(
    normalizeRateLimitStatus({
      available: true,
      plan: "free",
      daily_messages_limit: 10,
      daily_messages_remaining: 7,
      daily_quizzes_limit: 2,
      daily_quizzes_remaining: 1,
      daily_planners_limit: 2,
      daily_planners_remaining: 2,
      daily_notes_limit: 2,
      daily_notes_remaining: 0,
      resets_in_seconds: 1200,
    }),
    {
      available: true,
      plan: "free",
      messages: { used: 3, limit: 10, remaining: 7 },
      quizzes: { used: 1, limit: 2, remaining: 1 },
      planners: { used: 0, limit: 2, remaining: 2 },
      notes: { used: 2, limit: 2, remaining: 0 },
      resets_in_seconds: 1200,
    },
  );
});

test("rejects malformed quota status instead of displaying invented usage", () => {
  assert.throws(
    () =>
      normalizeRateLimitStatus({
        plan: "free",
        resets_in_seconds: 1200,
        daily_messages_limit: 10,
      }),
    /Rate limit values are invalid/,
  );
  assert.throws(() => normalizeRateLimitStatus(null), /must be an object/);
  assert.throws(
    () => normalizeRateLimitStatus({ available: false }),
    /status is unavailable/,
  );
});
