import assert from "node:assert/strict";
import test from "node:test";
import {
  isCurrentStreamEvent,
  isPersistedMessageId,
  mergeOlderMessages,
  reconcileLoadedMessages,
} from "../src/screens/conversation-recovery.mjs";

const message = (id, role, content, status = "complete") => ({ id, role, content, status });

test("recognizes server-persisted messages and local optimistic IDs", () => {
  assert.equal(isPersistedMessageId("a2c9-server-id"), true);
  assert.equal(isPersistedMessageId("user-123"), false);
  assert.equal(isPersistedMessageId("assistant-123"), false);
});

test("ignores late stream events after switching conversations", () => {
  assert.equal(isCurrentStreamEvent(4, 4, "thread-a", "thread-a"), true);
  assert.equal(isCurrentStreamEvent(4, 4, "thread-a", "thread-b"), false);
  assert.equal(isCurrentStreamEvent(3, 4, "thread-a", "thread-a"), false);
  assert.equal(isCurrentStreamEvent(4, 4, null, "thread-a"), false);
});

test("merges older pages without duplicate message IDs", () => {
  const merged = mergeOlderMessages(
    [message("1", "user", "old"), message("2", "assistant", "old answer")],
    [message("2", "assistant", "updated answer"), message("3", "user", "new")],
  );
  assert.deepEqual(
    merged.map((item) => item.id),
    ["1", "2", "3"],
  );
  assert.equal(merged[1].content, "updated answer");
});

test("recovers a persisted user turn after app restart without duplicating it", () => {
  const result = reconcileLoadedMessages(
    [message("server-user-1", "user", "Explain photosynthesis.")],
    {
      message: message("user-local-1", "user", "Explain photosynthesis.", "failed"),
      previousLastUserId: null,
    },
  );
  assert.equal(result.pendingPersisted, true);
  assert.equal(result.messages.filter((item) => item.role === "user").length, 1);
  assert.equal(result.messages.at(-1).status, "interrupted");
});

test("preserves an unsaved optimistic message as retryable after reload", () => {
  const result = reconcileLoadedMessages([], {
    message: message("user-local-2", "user", "Explain respiration."),
    previousLastUserId: null,
  });
  assert.equal(result.pendingPersisted, false);
  assert.equal(result.messages[0].status, "failed");
  assert.match(result.messages[0].errorText, /Retry to send it again/);
  assert.equal(result.messages[1].status, "interrupted");
});

test("marks a persisted partial assistant response interrupted after app restart", () => {
  const result = reconcileLoadedMessages(
    [
      message("server-user-2", "user", "Explain enzymes."),
      message("server-ai-2", "assistant", "Enzymes are", "streaming"),
    ],
    undefined,
  );
  assert.equal(result.messages.at(-1).status, "interrupted");
  assert.equal(result.messages.at(-1).content, "Enzymes are");
  assert.match(result.messages.at(-1).errorText, /partial answer is saved/);
});
