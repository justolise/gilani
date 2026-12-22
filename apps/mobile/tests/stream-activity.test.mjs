import assert from "node:assert/strict";
import test from "node:test";
import { formatStreamToolLabel, parseStreamActivity } from "../src/lib/streamActivity.ts";

test("formats only valid tool names from stream events", () => {
  assert.equal(formatStreamToolLabel("searchCurriculumNotes"), "Using search Curriculum Notes…");
  assert.equal(formatStreamToolLabel("evaluate-code"), "Using evaluate code…");
  assert.equal(formatStreamToolLabel("searchWeb<script>"), null);
  assert.equal(formatStreamToolLabel("x".repeat(65)), null);
});

test("accepts bounded activity events and rejects malformed events", () => {
  assert.deepEqual(parseStreamActivity("context", "Preparing study context", "active"), {
    id: "context",
    label: "Preparing study context",
    status: "active",
  });
  assert.equal(parseStreamActivity("context", " ", "active"), null);
  assert.equal(parseStreamActivity("context", "status", "unknown"), null);
  const long = parseStreamActivity("x".repeat(120), "y".repeat(200), "completed");
  assert.equal(long?.id.length, 100);
  assert.equal(long?.label.length, 160);
});
