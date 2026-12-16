import assert from "node:assert/strict";
import test from "node:test";
import katex from "katex";
import { preprocessLatex } from "./latexPreprocessor.ts";

function getDisplayMath(markdown) {
  const match = markdown.match(/\$\$\s*([\s\S]*?)\s*\$\$/);
  assert.ok(match, "expected a display-math block");
  return match[1];
}

test("wraps bare matrix environments from quiz options and renders them with KaTeX", () => {
  const source = String.raw`\begin{pmatrix} 2 & -5 -1 & 3 \end{pmatrix}`;
  const math = getDisplayMath(preprocessLatex(source));
  assert.match(math, /\\begin\{pmatrix\}/);
  assert.doesNotThrow(() => katex.renderToString(math, { throwOnError: true, displayMode: true }));
});

test("repairs a double-escaped matrix closer without changing a valid row break", () => {
  const source = String.raw`\begin{pmatrix}1 & 2 \\ 3 & 4 \\end{pmatrix}`;
  const math = getDisplayMath(preprocessLatex(source));
  assert.match(math, /\\end\{pmatrix\}/);
  assert.doesNotThrow(() => katex.renderToString(math, { throwOnError: true, displayMode: true }));
});

test("wraps nested bare fractions as one expression", () => {
  const source = String.raw`x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a}`;
  const processed = preprocessLatex(source);
  assert.match(processed, /^\$[\s\S]+\$$/);
  assert.doesNotThrow(() => katex.renderToString(processed.slice(1, -1), { throwOnError: true }));
});

test("does not rewrite LaTeX row breaks inside fenced code", () => {
  const fence = String.fromCharCode(96).repeat(3);
  const rowBreak = "\\".repeat(2);
  const source = fence + "text\nleft " + rowBreak + " right\n" + fence;
  assert.equal(preprocessLatex(source), source);
});

test("does not rewrite LaTeX row breaks inside inline code", () => {
  const tick = String.fromCharCode(96);
  const rowBreak = "\\".repeat(2);
  const source = "Use " + tick + "left " + rowBreak + " right" + tick + " in the example.";
  assert.equal(preprocessLatex(source), source);
});

test("keeps already delimited matrix math intact", () => {
  const source = String.raw`$A = \begin{pmatrix}1 & 2 \\ 3 & 4\end{pmatrix}$`;
  const processed = preprocessLatex(source);
  assert.equal((processed.match(/\$\$/g) ?? []).length, 0);
  assert.match(processed, /\$A = \\begin\{pmatrix\}/);
});
