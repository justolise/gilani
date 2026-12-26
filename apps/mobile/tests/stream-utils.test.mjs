import assert from "node:assert/strict";
import test from "node:test";
import {
  getIncompleteStreamError,
  parseApiErrorBody,
  parseSseLine,
} from "../src/api/stream-utils.mjs";

test("parses a final SSE data frame without a trailing newline", () => {
  assert.deepEqual(parseSseLine('data: {"type":"text-delta","textDelta":"hello"}'), {
    done: false,
    event: { type: "text-delta", textDelta: "hello" },
  });
});

test("recognizes the terminal DONE frame", () => {
  assert.deepEqual(parseSseLine("data: [DONE]"), { done: true });
});

test("parses persisted user-message annotations", () => {
  const parsed = parseSseLine(
    'data: {"type":"message-annotations","annotations":[{"userMessageId":"user-123"}]}',
  );
  assert.equal(parsed?.event?.type, "annotations");
  assert.equal(parsed?.event?.userMessageId, "user-123");
});

test("extracts nested streaming errors", () => {
  const parsed = parseSseLine(
    'data: {"type":"error","error":{"detail":{"message":"Conversation is busy"},"code":"CHAT_BUSY"}}',
  );
  assert.deepEqual(parsed, {
    done: false,
    event: { type: "error", errorText: "Conversation is busy" },
  });
});

test("ignores malformed frames, comments, and unknown event types", () => {
  assert.equal(parseSseLine(": keepalive"), null);
  assert.equal(parseSseLine("data: {not-json}"), null);
  assert.equal(parseSseLine('data: {"type":"future-event"}'), null);
});

test("extracts nested API error message, code, and retry-after", () => {
  assert.deepEqual(
    parseApiErrorBody(
      JSON.stringify({
        detail: { error: { message: "Please retry shortly", code: "RATE_LIMITED" } },
      }),
      429,
      "17",
    ),
    { message: "Please retry shortly", code: "RATE_LIMITED", retryAfter: 17 },
  );
});

test("preserves plain-text API errors and ignores invalid retry-after values", () => {
  assert.deepEqual(parseApiErrorBody("Service unavailable", 503, "soon"), {
    message: "Service unavailable",
    code: undefined,
    retryAfter: undefined,
  });
});

test("parses real tool-call activity events", () => {
  assert.deepEqual(
    parseSseLine('data: {"type":"tool-call","toolCallId":"call-1","toolName":"searchWeb"}'),
    {
      done: false,
      event: { type: "tool-call", toolCallId: "call-1", toolName: "searchWeb" },
    },
  );
});

test("does not expose reasoning stream frames to the client", () => {
  assert.equal(parseSseLine('data: {"type":"reasoning","text":"private reasoning"}'), null);
});

test("treats an EOF without the terminal DONE frame as an interrupted stream", () => {
  assert.equal(
    getIncompleteStreamError(false),
    "The connection closed before the tutor finished. Your partial answer is saved; retry to continue.",
  );
});

test("does not report an error when the terminal DONE frame was received", () => {
  assert.equal(getIncompleteStreamError(true), null);
});
