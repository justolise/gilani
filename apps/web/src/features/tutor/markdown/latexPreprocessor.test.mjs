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


test("recovers an accounting array mistakenly wrapped in a code fence", () => {
  const fence = String.fromCharCode(96).repeat(3);
  const source = [
    "### Step 2: Adjusted Cash Book",
    "**code**",
    fence + "code",
    "\\hline",
    "\\textbf{Dr.} & \\multicolumn{2}{c}{\\textbf{Adjusted Cash Book}} & \\textbf{Cr.}",
    "\\hline",
    "\\text{Particulars} & \\text{Amount} & \\text{Particulars} & \\text{Amount}",
    "\\hline",
    "\\text{Customer direct deposit} & 15000 & \\text{Balance b/d} & 18500",
    "\\hline",
    "\\textbf{Balance c/d} & \\mathbf{8700} & &",
    "\\hline",
    "\\end{array}$$",
    "#### Calculation Verification:",
    "Net balance is an overdraft.",
    "### Step 3: Bank Reconciliation Statement",
    "Reconciliation details follow.",
    fence,
  ].join("\n");

  const processed = preprocessLatex(source);
  assert.doesNotMatch(processed, new RegExp(fence + "code"));
  assert.doesNotMatch(processed, /\*\*code\*\*/);
  assert.match(processed, /#### Calculation Verification:/);
  assert.match(processed, /### Step 3: Bank Reconciliation Statement/);

  const math = getDisplayMath(processed);
  assert.match(math, /\\begin\{array\}\{lrrr\}/);
  assert.match(math, /\\\\/);
  assert.doesNotMatch(math, /\\multicolumn/);
  assert.doesNotThrow(() => katex.renderToString(math, { throwOnError: true, displayMode: true }));
});


test("recovers a bare accounting table without a code fence or array opener", () => {
  const source = [
    "Current Assets:",
    "\\hline",
    "\\textbf{Particulars} & \\textbf{Amount (\\textcurrency)}",
    "\\hline",
    "\\text{Cash and Cash Equivalents (Adjusted)} & XXX",
    "\\hline",
    "\\text{Accounts Receivable} & XXX",
    "\\hline",
    "\\end{array}$$",
    "Total Current Assets is shown below the table.",
  ].join("\n");

  const processed = preprocessLatex(source);
  const math = getDisplayMath(processed);

  assert.match(math, /\\begin\{array\}\{lr\}/);
  assert.match(math, /\\\\/);
  assert.doesNotMatch(math, /\\textcurrency/);
  assert.match(math, /\\text\{KES\}/);
  assert.match(processed, /Current Assets:/);
  assert.match(processed, /Total Current Assets is shown below the table/);
  assert.doesNotThrow(() => katex.renderToString(math, { throwOnError: true, displayMode: true }));
});

test("recovers LaTeX-labelled code fences but preserves ordinary code fences", () => {
  const fence = String.fromCharCode(96).repeat(3);
  const source = [
    fence + "latex",
    "\\hline",
    "\\text{Item} & 100",
    "\\hline",
    "\\end{array}",
    fence,
    "",
    fence + "python",
    "print('leave this code alone')",
    fence,
  ].join("\n");

  const processed = preprocessLatex(source);
  assert.match(processed, /\\begin\{array\}\{lr\}/);
  assert.match(processed, /print\('leave this code alone'\)/);
  assert.doesNotMatch(processed, new RegExp(fence + "latex"));
  assert.doesNotThrow(() => katex.renderToString(getDisplayMath(processed), { throwOnError: true, displayMode: true }));
});


test("recovers the student's bank reconciliation output when a bare code label precedes the array", () => {
  const source = [
    "Bank Reconciliation Balance Sheet",
    "code",
    "",
    "\\hline",
    "\\textbf{Particulars} & \\textbf{Amount (\\textcurrency)} & \\textbf{Amount (\\textcurrency)}",
    "\\hline",
    "\\textbf{Balance as per Bank Statement} & & \\mathbf{XXX}",
    "\\text{Add: Deposits in Transit} & +XXX &",
    "\\text{Less: Unpresented Cheques} & -XXX &",
    "\\hline",
    "\\textbf{Adjusted Bank Balance} & & \\mathbf{XXX}",
    "\\hline",
    "\\textbf{Balance as per Cash Book} & & \\mathbf{XXX}",
    "\\text{Add: Direct Bank Deposits} & +XXX &",
    "\\text{Less: Bank Charges} & -XXX &",
    "\\text{Less: Dishonoured Cheques} & -XXX &",
    "\\hline",
    "\\textbf{Adjusted Cash Book Balance} & & \\mathbf{XXX}",
    "\\hline",
    "\\end{array}$$",
  ].join("\n");

  const processed = preprocessLatex(source);
  assert.doesNotMatch(processed, /^code$/m);
  assert.doesNotMatch(processed, /\\hline/);
  const math = getDisplayMath(processed);
  assert.match(math, /\\begin\{array\}\{lrr\}/);
  assert.match(math, /\\text\{KES\}/);
  assert.doesNotThrow(() => katex.renderToString(math, { throwOnError: true, displayMode: true }));
});
