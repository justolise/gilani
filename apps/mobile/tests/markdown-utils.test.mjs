import assert from "node:assert/strict";
import test from "node:test";
import {
  groupPracticeCallouts,
  isMarkdownTableSeparator,
  parseInlineMarkdown,
  parseListItem,
  parseMarkdownTableRow,
} from "../src/lib/markdown/markdownUtils.mjs";

const tick = String.fromCharCode(96);
const fence = tick.repeat(3);

test("parses nested inline emphasis without losing the inner markdown", () => {
  const tokens = parseInlineMarkdown("**important _idea_**");
  assert.equal(tokens.length, 1);
  assert.equal(tokens[0].type, "bold");
  assert.deepEqual(
    parseInlineMarkdown(tokens[0].text).map((token) => token.type),
    ["text", "italic"],
  );
});

test("parses GFM strikethrough, inline code, links, and bare URLs", () => {
  const tokens = parseInlineMarkdown(
    "~~removed~~ " +
      tick +
      "const x = 1" +
      tick +
      " [Open](https://example.com) https://example.org.",
  );
  assert.deepEqual(
    tokens.filter((token) => token.type !== "text").map((token) => token.type),
    ["strike", "code", "link", "link"],
  );
  assert.equal(tokens.at(-1).text, ".");
});

test("parses unordered, ordered, nested, and task list items", () => {
  assert.deepEqual(parseListItem("  - [x] completed"), {
    kind: "task",
    marker: "-",
    content: "completed",
    indent: 2,
    checked: true,
  });
  assert.equal(parseListItem("3) second step").kind, "ordered");
  assert.equal(parseListItem("    + nested point").indent, 4);
  assert.equal(parseListItem("not a list item"), null);
});

test("parses GFM table rows with optional outer pipes and escaped cell pipes", () => {
  assert.deepEqual(parseMarkdownTableRow("| Topic | Score |"), ["Topic", "Score"]);
  assert.deepEqual(parseMarkdownTableRow("Topic | Score"), ["Topic", "Score"]);
  const tableLine = "| Formula | " + tick + "a\\|b" + tick + " |";
  assert.deepEqual(parseMarkdownTableRow(tableLine), ["Formula", tick + "a|b" + tick]);
  assert.equal(isMarkdownTableSeparator([":---", "---:", ":---:"]), true);
  assert.equal(isMarkdownTableSeparator(["--", "---"]), false);
});

test("groups consecutive practice callouts and leaves fenced examples alone", () => {
  const source = [
    "> [!PRACTICE]",
    "> First question",
    "",
    "> [!PRACTICE]",
    "> Second question",
    "",
    fence + "markdown",
    "> [!PRACTICE]",
    "> Example only",
    fence,
  ].join("\n");
  const grouped = groupPracticeCallouts(source);
  assert.match(grouped, /> \[!PRACTICE_GROUP\]/);
  assert.match(grouped, /> ---/);
  assert.match(grouped, /> \[!PRACTICE\]\n> Example only/);
  assert.equal((grouped.match(/\[!PRACTICE_GROUP\]/g) ?? []).length, 1);
});
