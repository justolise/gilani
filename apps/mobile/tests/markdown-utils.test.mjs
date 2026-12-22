import assert from "node:assert/strict";
import test from "node:test";
import { parseInlineMarkdown, parseListItem } from "../src/lib/markdown/markdownUtils.mjs";

test("parses CommonMark emphasis, strong, strike-through, and inline code", () => {
  assert.deepEqual(
    parseInlineMarkdown("**bold** _italic_ ~~removed~~ \x60code\x60"),
    [
      { type: "bold", text: "bold" },
      { type: "text", text: " " },
      { type: "italic", text: "italic" },
      { type: "text", text: " " },
      { type: "strike", text: "removed" },
      { type: "text", text: " " },
      { type: "code", text: "code" },
    ],
  );
});

test("supports GFM-style bare, angle-bracket, www, and Markdown links", () => {
  assert.deepEqual(
    parseInlineMarkdown(
      "[site](https://example.com) <https://docs.example.com> www.example.org https://gilaniai.site.",
    ),
    [
      { type: "link", text: "site", href: "https://example.com" },
      { type: "text", text: " " },
      { type: "link", text: "https://docs.example.com", href: "https://docs.example.com" },
      { type: "text", text: " " },
      { type: "link", text: "www.example.org", href: "https://www.example.org" },
      { type: "text", text: " " },
      { type: "link", text: "https://gilaniai.site", href: "https://gilaniai.site" },
      { type: "text", text: "." },
    ],
  );
});

test("leaves unsafe Markdown link schemes as plain text", () => {
  assert.deepEqual(
    parseInlineMarkdown("[bad](javascript:alert(1))"),
    [{ type: "text", text: "[bad](javascript:alert(1))" }],
  );
});

test("parses unordered and ordered list markers", () => {
  assert.deepEqual(parseListItem("- First"), {
    kind: "bullet",
    marker: "-",
    content: "First",
    indent: 0,
    checked: false,
  });
  assert.deepEqual(parseListItem("2) Second"), {
    kind: "ordered",
    marker: "2)",
    content: "Second",
    indent: 0,
    checked: false,
  });
});

test("parses checked, unchecked, and nested GFM task items", () => {
  assert.deepEqual(parseListItem("- [x] Done"), {
    kind: "task",
    marker: "-",
    content: "Done",
    indent: 0,
    checked: true,
  });
  assert.deepEqual(parseListItem("  * [ ] Pending"), {
    kind: "task",
    marker: "*",
    content: "Pending",
    indent: 2,
    checked: false,
  });
  assert.equal(parseListItem("ordinary paragraph"), null);
});
