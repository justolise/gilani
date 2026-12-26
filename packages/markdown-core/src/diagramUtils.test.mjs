import test from "node:test";
import assert from "node:assert/strict";
import {
  compileGraphExpression,
  prepareMermaidSource,
  renderFunctionGraphSvg,
  sanitizeHtml,
  sanitizeSvg,
} from "./diagramUtils.ts";
import { validateEducationalBlock } from "./educationalBlockValidation.ts";

test("prepareMermaidSource strips \\ce wrappers inside Mermaid labels", () => {
  const input = 'flowchart LR\n  A["\\ce{2H2 + O2 -> 2H2O}"] --> B["Done"]';
  const out = prepareMermaidSource(input);
  assert.ok(!out.includes("\\ce{"));
  assert.ok(out.includes("2H2 + O2 → 2H2O"));
});

test("sanitizeSvg strips script tags and event handlers", () => {
  const dirty =
    '<svg viewBox="0 0 10 10"><script>alert(1)</script><circle cx="5" cy="5" r="4" onclick="evil()" fill="#b04203" /></svg>';
  const clean = sanitizeSvg(dirty);
  assert.ok(!clean.includes("<script"));
  assert.ok(!clean.includes("onclick"));
  assert.ok(clean.includes('<circle cx="5" cy="5" r="4" fill="#b04203" />'));
});

test("sanitizeSvg preserves AI SVGs with XML prolog, comments, and rgba colors", () => {
  const aiSvg =
    '<?xml version="1.0" encoding="UTF-8"?>\n<svg viewBox="0 0 200 100"><!-- Battery --><rect x="10" y="10" width="80" height="40" fill="rgba(59, 130, 246, 0.2)" stroke="#3b82f6" /></svg>';
  const clean = sanitizeSvg(aiSvg);
  assert.ok(clean.includes("<svg"));
  assert.ok(clean.includes('fill="rgba(59, 130, 246, 0.2)"'));
  assert.ok(!clean.includes("Battery"));
  assert.ok(!clean.includes("<?xml"));
});

test("sanitizeSvg rejects DTD and entity declarations", () => {
  assert.equal(sanitizeSvg('<!DOCTYPE svg [<!ENTITY x "y">]><svg></svg>'), "");
});

test("sanitizeHtml keeps safe formatting tags and drops scripts", () => {
  const dirty = "<div><strong>Hello</strong><script>alert(1)</script></div>";
  assert.equal(sanitizeHtml(dirty), "<div><strong>Hello</strong></div>");
});

test("compileGraphExpression and renderFunctionGraphSvg support expressions and points", () => {
  const fn = compileGraphExpression("2x + 1");
  assert.ok(fn);
  assert.equal(fn(3), 7);

  const result = renderFunctionGraphSvg(
    JSON.stringify({
      xAxis: { domain: [0, 100], label: "Temperature (°C)" },
      yAxis: { domain: [0, 60], label: "Solubility" },
      data: [
        {
          points: [
            [0, 6],
            [100, 58],
          ],
          label: "KClO3",
        },
      ],
    }),
    { gridColor: "#333", axisColor: "#aaa", labelColor: "#fff" },
  );
  assert.ok(result.svg.includes("<svg"));
  assert.ok(result.svg.includes("Temperature (°C)"));
  assert.ok(result.svg.includes("<circle"));
  assert.equal(result.legend.length, 1);
  assert.equal(result.legend[0].label, "KClO3");
});

test("validateEducationalBlock accepts points-only datasets for scatter, solubility, and yield plots", () => {
  const payload = JSON.stringify({
    xAxis: { domain: [0, 100], label: "Fertilizer (kg/ha)" },
    yAxis: { domain: [0, 60], label: "Maize Yield (bags/ha)" },
    data: [
      {
        points: [
          [0, 12],
          [50, 34],
          [100, 48],
        ],
        label: "Yield Curve",
      },
    ],
  });
  assert.deepEqual(validateEducationalBlock("graph", payload), { valid: true });
});
