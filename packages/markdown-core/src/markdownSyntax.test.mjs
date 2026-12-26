import assert from "node:assert/strict";
import test from "node:test";
import {
  isMarkdownTableSeparator,
  parseInlineMarkdown,
  parseListItem,
  parseMarkdownTableRow,
} from "./markdownSyntax.ts";

test("tokenizes inline emphasis, code, links, and plain text", () => {
  assert.deepEqual(
    parseInlineMarkdown("**bold** and *italic* `code` [site](https://example.com)"),
    [
      { type: "bold", text: "bold" },
      { type: "text", text: " and " },
      { type: "italic", text: "italic" },
      { type: "text", text: " " },
      { type: "code", text: "code" },
      { type: "text", text: " " },
      { type: "link", text: "site", href: "https://example.com" },
    ],
  );
});

test("parses ordered, bullet, and task list items with nesting indentation", () => {
  assert.deepEqual(parseListItem("  2. [x] completed"), {
    kind: "task",
    marker: "2.",
    content: "completed",
    indent: 2,
    checked: true,
  });
  assert.equal(parseListItem("- bullet")?.kind, "bullet");
  assert.equal(parseListItem("3) ordered")?.kind, "ordered");
  assert.equal(parseListItem("not a list"), null);
});

test("parses table cells without splitting escaped pipes or code spans", () => {
  assert.deepEqual(parseMarkdownTableRow("| Name | `a|b` | escaped \\| pipe |"), [
    "Name",
    "`a|b`",
    "escaped | pipe",
  ]);
  assert.equal(isMarkdownTableSeparator([":---", "---:", ":---:"]), true);
  assert.equal(isMarkdownTableSeparator(["---", "text"]), false);
});

test("recognizes empty list markers so the document parser can safely discard them", () => {
  assert.deepEqual(parseListItem("2."), {
    kind: "ordered",
    marker: "2.",
    content: "",
    indent: 0,
    checked: false,
  });
  assert.deepEqual(parseListItem("- "), {
    kind: "bullet",
    marker: "-",
    content: "",
    indent: 0,
    checked: false,
  });
});

test("does not parse intraword underscores like log_a(xy) = log_a(x) as italics", () => {
  assert.deepEqual(parseInlineMarkdown("log_a(xy) = log_a(x) + log_a(y)"), [
    { type: "text", text: "log_a(xy) = log_a(x) + log_a(y)" },
  ]);
});
