import React, { useEffect, useId, useMemo, useRef } from "react";
import type { Board } from "jsxgraph";
import katex from "katex";

/* ── Safe Math Expression Compiler (no arbitrary eval) ───────────────────── */
const FUNC_MAP: Record<string, string> = {
  sin: "Math.sin",
  cos: "Math.cos",
  tan: "Math.tan",
  asin: "Math.asin",
  acos: "Math.acos",
  atan: "Math.atan",
  sinh: "Math.sinh",
  cosh: "Math.cosh",
  tanh: "Math.tanh",
  sqrt: "Math.sqrt",
  abs: "Math.abs",
  exp: "Math.exp",
  ln: "Math.log",
  log: "Math.log10",
  log10: "Math.log10",
  log2: "Math.log2",
  floor: "Math.floor",
  ceil: "Math.ceil",
  round: "Math.round",
  min: "Math.min",
  max: "Math.max",
  pow: "Math.pow",
  sign: "Math.sign",
};
const CONST_MAP: Record<string, string> = { pi: "Math.PI", e: "Math.E" };

function compileMathExpr(expr: string): ((x: number) => number) | null {
  if (!expr || expr.length > 200) return null;
  let safe = expr.replace(/[A-Za-z_][A-Za-z0-9_]*/g, (id) => {
    const lower = id.toLowerCase();
    if (lower === "x") return "x";
    if (CONST_MAP[lower]) return CONST_MAP[lower];
    if (FUNC_MAP[lower]) return FUNC_MAP[lower];
    return "\0INVALID\0";
  });
  if (safe.includes("\0INVALID\0")) return null;
  safe = safe.replace(/\^/g, "**");
  if (!/^[0-9+\-*/%.,()\sA-Za-z_]*$/.test(safe)) return null;
  const stripped = safe.replace(/Math\.[a-zA-Z0-9]+/g, "").replace(/\bx\b/g, "");
  if (/[A-Za-z_]/.test(stripped)) return null;
  try {
    const fn = new Function(
      "x",
      `"use strict"; const r = (${safe}); return (typeof r === "number" && isFinite(r)) ? r : NaN;`,
    );
    fn(1);
    return fn as (x: number) => number;
  } catch {
    return null;
  }
}

function niceStep(range: number): number {
  if (!isFinite(range) || range <= 0) return 1;
  const raw = range / 8;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
  return step * mag;
}

const PALETTE = ["#c2410c", "#2563eb", "#059669", "#7c3aed", "#db2777", "#d97706"];

const InlineKatex: React.FC<{ math: string }> = ({ math }) => {
  const html = useMemo(
    () =>
      katex.renderToString(math, {
        throwOnError: false,
        strict: false,
        displayMode: false,
      }),
    [math],
  );
  return <span dangerouslySetInnerHTML={{ __html: html }} />;
};

/* ── Function Plot Renderer ──────────────────────────────────────────────── */

interface GraphSpec {
  title?: string;
  functions?: { expr: string; label?: string; color?: string }[];
  expr?: string;
  xMin?: number;
  xMax?: number;
  yMin?: number;
  yMax?: number;
  points?: { x: number; y: number; label?: string }[];
}

export const FunctionGraphBlock: React.FC<{ code: string }> = ({ code }) => {
  const spec = useMemo<GraphSpec | null>(() => {
    try {
      const parsed = JSON.parse(code) as GraphSpec & {
        data?: Array<{ fn?: string; expr?: string; color?: string; label?: string }>;
        xAxis?: { label?: string; domain?: [number, number] };
        yAxis?: { label?: string; domain?: [number, number] };
      };
      if (parsed && !parsed.functions && Array.isArray(parsed.data)) {
        parsed.functions = parsed.data
          .filter((d) => typeof (d.expr ?? d.fn) === "string")
          .map((d) => ({
            expr: (d.expr ?? d.fn) as string,
            color: d.color,
            label: d.label,
          }));
      }
      if (parsed && !parsed.xRange && parsed.xAxis?.domain) {
        parsed.xRange = parsed.xAxis.domain;
      }
      if (parsed && !parsed.yRange && parsed.yAxis?.domain) {
        parsed.yRange = parsed.yAxis.domain;
      }
      if (parsed && !parsed.xLabel && parsed.xAxis?.label) {
        parsed.xLabel = parsed.xAxis.label;
      }
      if (parsed && !parsed.yLabel && parsed.yAxis?.label) {
        parsed.yLabel = parsed.yAxis.label;
      }
      if (parsed && !parsed.functions && parsed.expr) {
        parsed.functions = [{ expr: parsed.expr }];
      }
      return parsed;
    } catch {
      return code.trim() ? { functions: [{ expr: code.trim() }] } : null;
    }
  }, [code]);

  const fns = useMemo(() => spec?.functions || [], [spec]);
  const compiled = useMemo(
    () =>
      fns.map((f, idx) => ({
        ...f,
        color: f.color || PALETTE[idx % PALETTE.length],
        fn: compileMathExpr(f.expr),
      })),
    [fns],
  );

  if (!spec || compiled.length === 0 || compiled.every((c) => !c.fn)) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs font-mono text-foreground-muted">
        Function specification: {code}
      </div>
    );
  }

  const xMin = spec.xMin ?? -10;
  const xMax = spec.xMax ?? 10;
  const yMin = spec.yMin ?? -10;
  const yMax = spec.yMax ?? 10;
  const W = 520;
  const H = 320;
  const PAD = 36;
  const mapX = (x: number) => PAD + ((x - xMin) / (xMax - xMin)) * (W - 2 * PAD);
  const mapY = (y: number) => H - PAD - ((y - yMin) / (yMax - yMin)) * (H - 2 * PAD);

  const xStep = niceStep(xMax - xMin);
  const yStep = niceStep(yMax - yMin);
  const xTicks: number[] = [];
  for (let x = Math.ceil(xMin / xStep) * xStep; x <= xMax; x += xStep) {
    xTicks.push(Math.round(x * 1e6) / 1e6);
  }
  const yTicks: number[] = [];
  for (let y = Math.ceil(yMin / yStep) * yStep; y <= yMax; y += yStep) {
    yTicks.push(Math.round(y * 1e6) / 1e6);
  }

  const paths = compiled.map((c) => {
    if (!c.fn) return "";
    const samples = 240;
    const cmds: string[] = [];
    let drawing = false;
    let prevY = NaN;
    for (let i = 0; i <= samples; i++) {
      const x = xMin + (i / samples) * (xMax - xMin);
      const y = c.fn(x);
      const inRange =
        isFinite(y) && y >= yMin - (yMax - yMin) * 0.5 && y <= yMax + (yMax - yMin) * 0.5;
      const jump = isFinite(prevY) && Math.abs(y - prevY) > (yMax - yMin) * 0.8;
      if (!inRange || jump) {
        drawing = false;
      } else {
        const px = mapX(x).toFixed(1);
        const py = Math.min(H - PAD + 8, Math.max(PAD - 8, mapY(y))).toFixed(1);
        cmds.push(`${drawing ? "L" : "M"}${px},${py}`);
        drawing = true;
      }
      prevY = y;
    }
    return cmds.join(" ");
  });

  const zeroX = xMin <= 0 && xMax >= 0 ? mapX(0) : null;
  const zeroY = yMin <= 0 && yMax >= 0 ? mapY(0) : null;

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-3.5 py-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
          {spec.title || "Function Graph"}
        </span>
        <div className="flex flex-wrap gap-2">
          {compiled.map((c, idx) => (
            <span
              key={idx}
              className="inline-flex items-center gap-1.5 text-[11px] text-foreground"
            >
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: c.color }} />
              <span className="font-mono">{c.label || `y = ${c.expr}`}</span>
            </span>
          ))}
        </div>
      </div>
      <div className="p-3 flex justify-center overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-130 h-auto text-foreground">
          {xTicks.map((x) => (
            <g key={`x-${x}`}>
              <line
                x1={mapX(x)}
                y1={PAD}
                x2={mapX(x)}
                y2={H - PAD}
                stroke="currentColor"
                strokeOpacity="0.1"
              />
              <text
                x={mapX(x)}
                y={H - PAD + 14}
                textAnchor="middle"
                fontSize="10"
                fill="currentColor"
                fillOpacity="0.6"
              >
                {x}
              </text>
            </g>
          ))}
          {yTicks.map((y) => (
            <g key={`y-${y}`}>
              <line
                x1={PAD}
                y1={mapY(y)}
                x2={W - PAD}
                y2={mapY(y)}
                stroke="currentColor"
                strokeOpacity="0.1"
              />
              <text
                x={PAD - 6}
                y={mapY(y) + 3}
                textAnchor="end"
                fontSize="10"
                fill="currentColor"
                fillOpacity="0.6"
              >
                {y}
              </text>
            </g>
          ))}
          {zeroX !== null && (
            <line
              x1={zeroX}
              y1={PAD}
              x2={zeroX}
              y2={H - PAD}
              stroke="currentColor"
              strokeOpacity="0.45"
              strokeWidth="1.2"
            />
          )}
          {zeroY !== null && (
            <line
              x1={PAD}
              y1={zeroY}
              x2={W - PAD}
              y2={zeroY}
              stroke="currentColor"
              strokeOpacity="0.45"
              strokeWidth="1.2"
            />
          )}
          {paths.map((d, idx) =>
            d ? (
              <path
                key={idx}
                d={d}
                fill="none"
                stroke={compiled[idx].color}
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            ) : null,
          )}
          {(spec.points || []).map((pt, idx) => (
            <g key={`pt-${idx}`}>
              <circle cx={mapX(pt.x)} cy={mapY(pt.y)} r="4" fill="#c2410c" />
              {pt.label && (
                <text
                  x={mapX(pt.x) + 6}
                  y={mapY(pt.y) - 6}
                  fontSize="11"
                  fontWeight="600"
                  fill="currentColor"
                >
                  {pt.label}
                </text>
              )}
            </g>
          ))}
        </svg>
      </div>
    </div>
  );
};

/* ── Geometry Renderer (JSXGraph) ────────────────────────────────────────── */

interface GeometrySpec {
  title?: string;
  boundingbox?: [number, number, number, number];
  axis?: boolean;
  points?: { name: string; coords: [number, number]; label?: string; color?: string }[];
  segments?: [string, string][];
  polygons?: string[][];
  circles?: { center: string; through?: string; radius?: number; color?: string }[];
  angles?: { points: [string, string, string]; name?: string; radius?: number }[];
}

export const GeometryBlock: React.FC<{ code: string }> = ({ code }) => {
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const boardId = `geom-${uid}`;
  const boardRef = useRef<HTMLDivElement>(null);

  const spec = useMemo<GeometrySpec | null>(() => {
    try {
      return JSON.parse(code) as GeometrySpec;
    } catch {
      return null;
    }
  }, [code]);

  useEffect(() => {
    if (!boardRef.current || !spec) return;
    let board: Board | null = null;
    let cancelled = false;

    import("jsxgraph").then((mod) => {
      if (cancelled || !boardRef.current) return;
      const JXG = mod.default || mod;
      board = JXG.JSXGraph.initBoard(boardId, {
        boundingbox: spec.boundingbox ?? [-6, 6, 6, -6],
        axis: spec.axis ?? true,
        grid: true,
        showCopyright: false,
        showNavigation: false,
      });

      const activeBoard = board;
      const pts: Record<string, unknown> = {};

      for (const p of spec.points || []) {
        pts[p.name] = activeBoard.create("point", p.coords, {
          name: p.label ?? p.name,
          strokeColor: p.color ?? "#c2410c",
          fillColor: p.color ?? "#c2410c",
          size: 3,
          fixed: true,
        });
      }
      for (const poly of spec.polygons || []) {
        const refPts = poly.map((n) => pts[n]).filter(Boolean);
        if (refPts.length >= 3) {
          activeBoard.create("polygon", refPts, {
            fillOpacity: 0.14,
            borders: { strokeColor: "#2563eb", strokeWidth: 2 },
          });
        }
      }
      for (const [a, b] of spec.segments || []) {
        if (pts[a] && pts[b]) {
          activeBoard.create("segment", [pts[a], pts[b]], {
            strokeColor: "#2563eb",
            strokeWidth: 2,
          });
        }
      }
      for (const c of spec.circles || []) {
        if (pts[c.center]) {
          const target = c.through && pts[c.through] ? pts[c.through] : (c.radius ?? 2);
          activeBoard.create("circle", [pts[c.center], target], {
            strokeColor: c.color ?? "#059669",
            strokeWidth: 2,
          });
        }
      }
      for (const ang of spec.angles || []) {
        const [p1, p2, p3] = ang.points;
        if (pts[p1] && pts[p2] && pts[p3]) {
          activeBoard.create("angle", [pts[p1], pts[p2], pts[p3]], {
            name: ang.name ?? "",
            radius: ang.radius ?? 1,
          });
        }
      }
    });

    return () => {
      cancelled = true;
      if (board) {
        const toFree = board;
        import("jsxgraph").then((mod) => {
          const JXG = mod.default || mod;
          JXG.JSXGraph.freeBoard(toFree);
        });
      }
    };
  }, [boardId, spec]);

  if (!spec) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs font-mono text-foreground-muted">
        Geometry specification: {code}
      </div>
    );
  }

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="border-b border-border bg-surface-muted/50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
        {spec.title || "Geometric Diagram"}
      </div>
      <div className="p-3 flex justify-center">
        <div id={boardId} ref={boardRef} className="w-full max-w-105 h-75 rounded-lg bg-white" />
      </div>
    </div>
  );
};

/* ── Physics Free Body Diagram ───────────────────────────────────────────── */

interface FbdSpec {
  title?: string;
  mass?: string | number;
  forces: { label?: string; mag: number; angle: number; color?: string }[];
}

export const FreeBodyDiagramBlock: React.FC<{ code: string }> = ({ code }) => {
  const spec = useMemo<FbdSpec | null>(() => {
    try {
      const parsed = JSON.parse(code) as FbdSpec;
      return parsed && Array.isArray(parsed.forces) ? parsed : null;
    } catch {
      return null;
    }
  }, [code]);

  if (!spec) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs font-mono text-foreground-muted">
        Free Body Diagram: {code}
      </div>
    );
  }

  const size = 320;
  const cx = size / 2;
  const cy = size / 2;
  const maxMag = Math.max(1, ...spec.forces.map((f) => Math.abs(f.mag) || 1));
  const maxLen = size / 2 - 44;

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="border-b border-border bg-surface-muted/50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
        {spec.title || "Free Body Diagram"}
      </div>
      <div className="p-3 flex flex-col items-center">
        <svg
          viewBox={`0 0 ${size} ${size}`}
          className="w-full max-w-[320px] h-auto text-foreground"
        >
          <line
            x1="12"
            y1={cy}
            x2={size - 12}
            y2={cy}
            stroke="currentColor"
            strokeOpacity="0.2"
            strokeDasharray="4 4"
          />
          <line
            x1={cx}
            y1="12"
            x2={cx}
            y2={size - 12}
            stroke="currentColor"
            strokeOpacity="0.2"
            strokeDasharray="4 4"
          />
          <circle cx={cx} cy={cy} r="10" fill="currentColor" />
          {spec.mass !== undefined && (
            <text x={cx + 14} y={cy - 10} fontSize="11" fontWeight="600" fill="currentColor">
              {spec.mass}
            </text>
          )}
          {spec.forces.map((f, idx) => {
            const rad = (f.angle * Math.PI) / 180;
            const len = Math.max(28, (Math.abs(f.mag) / maxMag) * maxLen);
            const ex = cx + Math.cos(rad) * len;
            const ey = cy - Math.sin(rad) * len;
            const color = f.color || PALETTE[idx % PALETTE.length];
            const headLen = 9;
            const a1 = rad + Math.PI * 0.82;
            const a2 = rad - Math.PI * 0.82;
            return (
              <g key={idx}>
                <line x1={cx} y1={cy} x2={ex} y2={ey} stroke={color} strokeWidth="2.5" />
                <polygon
                  points={`${ex},${ey} ${ex + Math.cos(a1) * headLen},${ey - Math.sin(a1) * headLen} ${ex + Math.cos(a2) * headLen},${ey - Math.sin(a2) * headLen}`}
                  fill={color}
                />
                {f.label && (
                  <text
                    x={ex + Math.cos(rad) * 14}
                    y={ey - Math.sin(rad) * 14}
                    textAnchor="middle"
                    fontSize="11"
                    fontWeight="600"
                    fill={color}
                  >
                    {f.label}
                  </text>
                )}
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
};

/* ── Physics Circuit Diagram ─────────────────────────────────────────────── */

interface CircuitSpec {
  title?: string;
  components?: { type: string; label?: string; value?: string }[];
}

export const CircuitDiagramBlock: React.FC<{ code: string }> = ({ code }) => {
  const spec = useMemo<CircuitSpec | null>(() => {
    try {
      return JSON.parse(code) as CircuitSpec;
    } catch {
      return null;
    }
  }, [code]);

  const comps = spec?.components || [];
  if (!spec || comps.length === 0) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs font-mono text-foreground-muted">
        Circuit specification: {code}
      </div>
    );
  }

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="border-b border-border bg-surface-muted/50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
        {spec.title || "Circuit Schematic"}
      </div>
      <div className="p-4 flex flex-wrap items-center justify-center gap-3">
        {comps.map((c, idx) => (
          <div
            key={idx}
            className="flex items-center gap-2 rounded-xl border border-border bg-surface-muted/60 px-3 py-2 text-xs"
          >
            <span className="font-semibold uppercase text-primary">{c.type}</span>
            {(c.label || c.value) && (
              <span className="font-mono text-foreground">
                {[c.label, c.value].filter(Boolean).join(" = ")}
              </span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
};

/* ── Structured Formula / Matrix / Reaction / Unit Cards ─────────────────── */

export const StructuredMathOrChemCard: React.FC<{ title: string; code: string }> = ({
  title,
  code,
}) => {
  const clean = code.trim();
  const isLatex = clean.includes("\\") || clean.includes("^") || clean.includes("_");
  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="border-b border-border bg-surface-muted/50 px-3.5 py-2 text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
        {title}
      </div>
      <div className="p-4 text-sm text-foreground overflow-x-auto">
        {isLatex ? (
          <InlineKatex math={clean} />
        ) : (
          <pre className="font-mono text-xs whitespace-pre-wrap">{clean}</pre>
        )}
      </div>
    </div>
  );
};
