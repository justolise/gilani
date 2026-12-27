import test from "node:test";
import assert from "node:assert/strict";
import { formatMathSymbols, formatTextForSpeech, replaceBareLatexSymbols } from "./mathSymbols.ts";

test("formatMathSymbols converts comparison, relation, and short LaTeX commands", () => {
  assert.equal(formatMathSymbols("x \\le 5 \\text{and} y \\ge 10"), "x ≤ 5 and y ≥ 10");
  assert.equal(
    formatMathSymbols("a \\leq b, c \\geq d, e \\neq f, g \\ne h"),
    "a ≤ b, c ≥ d, e ≠ f, g ≠ h",
  );
  assert.equal(formatMathSymbols("x \\lt 1 \\land y \\gt 2"), "x < 1 ∧ y > 2");
  assert.equal(
    formatMathSymbols("x \\approx 3.14, a \\equiv b, x \\propto y"),
    "x ≈ 3.14, a ≡ b, x ∝ y",
  );
  assert.equal(formatMathSymbols("p \\ll q \\gg r"), "p ≪ q ≫ r");
});

test("formatMathSymbols does not clobber longer commands sharing a prefix", () => {
  assert.equal(formatMathSymbols("\\left(x\\right)"), "\\left(x\\right)");
  assert.equal(formatMathSymbols("\\int_0^1 x"), "∫₀¹ x");
  assert.equal(formatMathSymbols("\\leqslant \\geqslant"), "⩽ ⩾");
});

test("formatMathSymbols converts set theory, logic, calculus, geometry, and Greek symbols", () => {
  assert.equal(
    formatMathSymbols("\\forall x \\in \\mathbb{R}, x \\notin \\emptyset"),
    "∀ x ∈ ℝ, x ∉ ∅",
  );
  assert.equal(formatMathSymbols("A \\subseteq B \\cup C \\cap D"), "A ⊆ B ∪ C ∩ D");
  assert.equal(
    formatMathSymbols("\\therefore \\angle ABC = 90\\circ, AB \\perp CD"),
    "∴ ∠ ABC = 90°, AB ⊥ CD",
  );
  assert.equal(formatMathSymbols("\\Delta y / \\Delta x \\implies \\partial f"), "Δ y / Δ x ⇒ ∂ f");
  assert.equal(formatMathSymbols("\\sqrt[3]{8} + \\frac{1}{2}"), "³√(8) + (1)/(2)");
});

test("replaceBareLatexSymbols converts prose commands while preserving inline code", () => {
  const input = "Use x \\le 5 and y \\ge 0, but keep `x \\le 5` as code.";
  assert.equal(replaceBareLatexSymbols(input), "Use x ≤ 5 and y ≥ 0, but keep `x \\le 5` as code.");
});

test("formatTextForSpeech strips diagrams, URLs, and callouts while keeping readable math", () => {
  const input = [
    "> [!TIP] Check [Khan Academy](https://example.com) when $x \\le 5$.",
    "```svg",
    "<svg viewBox=\"0 0 10 10\"><circle cx=\"5\" cy=\"5\" r=\"4\"/></svg>",
    "```",
  ].join("\n");
  const spoken = formatTextForSpeech(input);
  assert.ok(!spoken.includes("https://"));
  assert.ok(!spoken.includes("<svg"));
  assert.ok(!spoken.includes("[!TIP]"));
  assert.ok(spoken.includes("Check Khan Academy when x ≤ 5."));
});
