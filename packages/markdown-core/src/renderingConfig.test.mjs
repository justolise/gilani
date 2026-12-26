import assert from "node:assert/strict";
import test from "node:test";
import {
  MARKDOWN_CALLOUT_TYPES,
  MARKDOWN_KATEX_OPTIONS,
  needsRichKatexRendering,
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
  for (const kind of ["tutor", "quiz", "notes", "planner", "general"]) {
    assert.equal(typeof prepareMarkdownContent(source, { kind }), "string");
    assert.ok(prepareMarkdownContent(source, { kind }).length > 0);
  }
});

test("needsRichKatexRendering detects fractions, surds, logs, trig, calculus, and chemistry", () => {
  assert.equal(needsRichKatexRendering("The slope is $\\frac{dy}{dx}$."), true);
  assert.equal(needsRichKatexRendering("Solve $\\sqrt{b^2 - 4ac}$."), true);
  assert.equal(needsRichKatexRendering("Compute $\\sqrt[3]{8}$."), true);
  assert.equal(needsRichKatexRendering("Evaluate $\\log_2(x)$ and $\\sin^2\\theta$."), true);
  assert.equal(needsRichKatexRendering("Integrate $\\int_0^1 x^2\\,dx$."), true);
  assert.equal(needsRichKatexRendering("Reaction: $\\ce{2H2 + O2 -> 2H2O}$"), true);
  assert.equal(needsRichKatexRendering("Simple comparison x \\le 5 and y \\ge 2."), false);
  assert.equal(needsRichKatexRendering("Price is $5 and $10."), false);
});

test("provides university macros across physics, stats, business, and bio/chem", () => {
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\dv"], "\\frac{\\mathrm{d}#1}{\\mathrm{d}#2}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\pdv"], "\\frac{\\partial #1}{\\partial #2}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\E"], "\\mathbb{E}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\Var"], "\\operatorname{Var}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\NPV"], "\\operatorname{NPV}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\pH"], "\\operatorname{pH}");
  assert.equal(MARKDOWN_KATEX_OPTIONS.macros["\\SI"], "#1\\,\\mathrm{#2}");
});
