import assert from "node:assert/strict";
import test from "node:test";
import { prepareTutorMarkdown } from "./index.ts";

test("prepares the same LaTeX, chemistry, and practice callouts for every renderer", () => {
  const source = [
    "\\ce{2H2 + O2 -> 2H2O}",
    "",
    "> [!PRACTICE] First question",
    "> Work it out.",
    "",
    "> [!PRACTICE] Second question",
    "> Explain your answer.",
  ].join("\n");
  const prepared = prepareTutorMarkdown(source);
  assert.match(prepared, /\\ce\{2H2 \+ O2 \$\\rightarrow\$ 2H2O\}/);
  assert.match(prepared, /> \[!PRACTICE_GROUP\]/);
  assert.equal((prepared.match(/\[!PRACTICE\]/g) || []).length, 0);
});

test("heals incomplete formatting only while a tutor response is streaming", () => {
  assert.notEqual(prepareTutorMarkdown("Unclosed **bold", true), "Unclosed **bold");
  assert.equal(prepareTutorMarkdown("Unclosed **bold", false), "Unclosed **bold");
});

test("absorbs question text immediately after > [!PRACTICE] when > prefix is missing", () => {
  const source = [
    "> [!PRACTICE]",
    "Simplify completely: $\\log_{10}(64) - 3\\log_{10}(2) + \\log_{10}(25)$.",
  ].join("\n");
  const prepared = prepareTutorMarkdown(source);
  assert.match(prepared, /> \[!PRACTICE_GROUP\]\n> Simplify completely:/);
});

test("absorbs paragraph text immediately after > [!TIP] or > [!WARNING] when > prefix is missing", () => {
  const source = ["> [!TIP]", "Remember to check units before substituting."].join("\n");
  assert.equal(
    prepareTutorMarkdown(source),
    "> [!TIP]\n> Remember to check units before substituting.",
  );
});
