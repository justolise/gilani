import assert from "node:assert/strict";
import test from "node:test";
import { formatToolActivityLabel } from "./activityUtils.ts";

test("formats actual tool names as readable activity labels", () => {
  assert.equal(formatToolActivityLabel("searchCurriculumNotes"), "Using search Curriculum Notes…");
  assert.equal(
    formatToolActivityLabel("balance_chemical-equation"),
    "Using balance chemical equation…",
  );
});

test("rejects malformed or unsafe tool names", () => {
  assert.equal(formatToolActivityLabel(null), null);
  assert.equal(formatToolActivityLabel(""), null);
  assert.equal(formatToolActivityLabel("searchWeb<script>"), null);
  assert.equal(formatToolActivityLabel("x".repeat(65)), null);
});
