import assert from "node:assert/strict";
import test from "node:test";
import { parseMarkdownDocument } from "./markdownDocument.ts";

test("parses shared headings, paragraphs, tables, lists, quotes, math and fences", () => {
  const source = [
    "# Radiation",
    "",
    "First line",
    "continues here.",
    "",
    "| Name | Value |",
    "| --- | ---: |",
    "| Alpha | 2 |",
    "",
    "1. First",
    "2. Second",
    "",
    "> [!NOTE] Remember",
    "> Keep learning.",
    "",
    "$$",
    "x^2",
    "$$",
    "",
    "\`\`\`ts",
    "const answer = 42;",
    "\`\`\`",
  ].join("\n");
  const doc = parseMarkdownDocument(source);
  assert.deepEqual(
    doc.blocks.map((block) => block.type),
    ["heading", "paragraph", "table", "list", "blockquote", "math", "code"],
  );
  assert.deepEqual(doc.blocks[1], { type: "paragraph", lines: ["First line", "continues here."] });
  assert.deepEqual(doc.blocks[2], {
    type: "table",
    rows: [
      ["Name", "Value"],
      ["Alpha", "2"],
    ],
  });
  assert.deepEqual(doc.blocks[6], {
    type: "code",
    language: "ts",
    value: "const answer = 42;",
  });
});

test("supports tilde fences and does not swallow following paragraphs", () => {
  const doc = parseMarkdownDocument("~~~python\nprint('ok')\n~~~\n\nAfter code.");
  assert.deepEqual(
    doc.blocks.map((block) => block.type),
    ["code", "paragraph"],
  );
});

test("does not let $$ with trailing text or unclosed $$ swallow following headings or svg blocks", () => {
  const source = [
    "$$E^\\circ = +1.10\\text{ V}$$ *(1 mark)*",
    "",
    "### Solution to Question 4",
    "",
    "\`\`\`svg",
    '<svg viewBox="0 0 10 10"><circle cx="5" cy="5" r="3" /></svg>',
    "\`\`\`",
    "",
    "$$\\ce{Cu(s) -> Cu^2+(aq) + 2e^-}",
    "",
    "Next paragraph.",
  ].join("\n");
  const doc = parseMarkdownDocument(source);
  assert.equal(
    doc.blocks.some((b) => b.type === "code" && b.language === "svg"),
    true,
  );
  assert.equal(
    doc.blocks.some((b) => b.type === "heading" && b.text === "Solution to Question 4"),
    true,
  );
});


test("drops empty ordered and bullet markers instead of producing blank rows", () => {
  const doc = parseMarkdownDocument(["1. First item", "2.", "- ", "*", "3. Third item"].join("\n"));
  assert.deepEqual(doc.blocks, [{
    type: "list",
    ordered: true,
    items: [
      { marker: "1.", text: "First item", indent: 0, checked: false, task: false },
      { marker: "3.", text: "Third item", indent: 0, checked: false, task: false },
    ],
  }]);
});

test("keeps following paragraphs when a list contains only empty markers", () => {
  const doc = parseMarkdownDocument("-\n*\n\nFollowing explanation.");
  assert.deepEqual(doc.blocks, [{ type: "paragraph", lines: ["Following explanation."] }]);
});
