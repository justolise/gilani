import assert from "node:assert/strict";
import test from "node:test";
import {
  MARKDOWN_CALLOUT_TYPES,
  MARKDOWN_KATEX_OPTIONS,
  prepareMarkdownContent,
  resolveMarkdownCodeBlock,
  resolveMarkdownFencedCallout,
  isMarkdownCalloutType,
} from "./renderingConfig.ts";

test("resolves shared special block types and aliases", () => {
  assert.equal(resolveMarkdownCodeBlock("quiz"), "quiz");
  assert.equal(resolveMarkdownCodeBlock("chemistry:molecule"), "smiles");
  assert.equal(resolveMarkdownCodeBlock("physics:fbd"), "fbd");
  assert.equal(resolveMarkdownCodeBlock("unknown"), "code");
  assert.equal(resolveMarkdownCodeBlock("maths:matrix"), "math");
  assert.equal(resolveMarkdownFencedCallout("worked-example"), "EXAMPLE");
  assert.equal(resolveMarkdownFencedCallout("unknown"), null);
});

test("shares callout vocabulary and KaTeX macros", () => {
  assert.ok(MARKDOWN_CALLOUT_TYPES.includes("PRACTICE"));
  assert.equal(isMarkdownCalloutType("definition"), true);
  assert.equal(isMarkdownCalloutType("not-a-callout"), false);
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\vec"], "\\overrightarrow{#1}");
});

test("normalizes notes, quiz, planner and tutor content through one entry point", () => {
  const source = "Equation: \\(x^2\\)";
  for (const kind of ["tutor", "quiz", "notes", "planner", "general"] as const) {
    assert.equal(typeof prepareMarkdownContent(source, { kind }), "string");
    assert.ok(prepareMarkdownContent(source, { kind }).length > 0);
  }
});
