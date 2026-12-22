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
