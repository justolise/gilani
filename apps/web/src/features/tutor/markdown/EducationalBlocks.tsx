import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import type { Board } from "jsxgraph";
import { compileMathExpression } from "./safeMathExpression";
import katex from "katex";
import { repairMatrix } from "./latexPreprocessor";

function niceStep(range: number): number {
  if (!isFinite(range) || range <= 0) return 1;
  const raw = range / 8;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const norm = raw / mag;
  const step = norm < 1.5 ? 1 : norm < 3 ? 2 : norm < 7 ? 5 : 10;
  return step * mag;
}

const PALETTE = ["#c2410c", "#2563eb", "#059669", "#7c3aed", "#db2777", "#d97706"];

const InlineKatex: React.FC<{ math: string; displayMode?: boolean }> = ({
  math,
  displayMode = false,
}) => {
  const html = useMemo(() => {
    try {
      return katex.renderToString(repairMatrix(math), {
        throwOnError: true,
        strict: false,
        trust: false,
        displayMode,
      });
    } catch {
      return null;
    }
  }, [math, displayMode]);

  if (!html) {
    return (
      <span role="note" title="Equation could not be formatted; source preserved">
        <code className="font-mono text-xs whitespace-pre-wrap">{math}</code>
      </span>
    );
  }

  return displayMode ? (
    <div className="overflow-x-auto" dangerouslySetInnerHTML={{ __html: html }} />
  ) : (
    <span dangerouslySetInnerHTML={{ __html: html }} />
  );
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
      if (parsed && parsed.xAxis?.domain) {
        parsed.xMin ??= parsed.xAxis.domain[0];
        parsed.xMax ??= parsed.xAxis.domain[1];
      }
      if (parsed && parsed.yAxis?.domain) {
        parsed.yMin ??= parsed.yAxis.domain[0];
        parsed.yMax ??= parsed.yAxis.domain[1];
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
        fn: compileMathExpression(f.expr),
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
              <InlineKatex math={c.label || `y = ${c.expr}`} />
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
  const [failed, setFailed] = React.useState(false);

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

    import("jsxgraph")
      .then((mod) => {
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
        setFailed(false);
      })
      .catch(() => {
        if (!cancelled) setFailed(true);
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

  if (!spec || failed) {
    return (
      <div className="my-3 rounded-xl border border-border bg-surface-muted/40 p-3 text-xs text-foreground-muted">
        <p className="mb-2">
          {failed
            ? "The geometry renderer is unavailable. The original specification is preserved below."
            : "The geometry specification could not be parsed."}
        </p>
        <pre className="whitespace-pre-wrap font-mono">{code}</pre>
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
          <InlineKatex math={clean} displayMode={title.toLowerCase().includes("matrix")} />
        ) : (
          <pre className="font-mono text-xs whitespace-pre-wrap">{clean}</pre>
        )}
      </div>
    </div>
  );
};

/* ── Interactive HTML/CSS/JS Preview ─────────────────────────────────────── */

export const HtmlPreviewBlock: React.FC<{ code: string }> = ({ code }) => {
  const [tab, setTab] = useState<"preview" | "code">("preview");

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-3.5 py-2">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-foreground-muted">
          Interactive Preview
        </span>
        <div className="flex items-center gap-1 rounded-lg border border-border bg-surface p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setTab("preview")}
            className={`rounded-md px-2 py-0.5 font-medium transition-colors cursor-pointer ${
              tab === "preview"
                ? "bg-primary text-white"
                : "text-foreground-muted hover:text-foreground"
            }`}
          >
            Preview
          </button>
          <button
            type="button"
            onClick={() => setTab("code")}
            className={`rounded-md px-2 py-0.5 font-medium transition-colors cursor-pointer ${
              tab === "code"
                ? "bg-primary text-white"
                : "text-foreground-muted hover:text-foreground"
            }`}
          >
            Code
          </button>
        </div>
      </div>
      {tab === "preview" ? (
        <iframe
          title="Interactive HTML Preview"
          srcDoc={code}
          sandbox="allow-scripts"
          className="h-72 w-full bg-white"
        />
      ) : (
        <pre className="max-h-72 overflow-auto p-3.5 text-xs font-mono text-foreground">
          <code>{code}</code>
        </pre>
      )}
    </div>
  );
};

/* ── Interactive Inline Quiz ─────────────────────────────────────────────── */

interface QuizQuestionItem {
  question: string;
  options: string[];
  answerIndex: number;
  explanation?: string;
}

export const InteractiveQuizBlock: React.FC<{ code: string }> = ({ code }) => {
  const [answers, setAnswers] = useState<Record<number, number>>({});

  const parsed = useMemo(() => {
    try {
      return JSON.parse(code) as { title?: string; questions?: QuizQuestionItem[] };
    } catch {
      return null;
    }
  }, [code]);

  const questions = parsed?.questions || [];
  if (!parsed || questions.length === 0) {
    return (
      <pre className="my-3 overflow-x-auto rounded-xl border border-border bg-surface-muted/55 p-3 text-xs">
        <code>{code}</code>
      </pre>
    );
  }

  const answeredCount = Object.keys(answers).length;
  const correctCount = questions.reduce(
    (acc, q, idx) => (answers[idx] === q.answerIndex ? acc + 1 : acc),
    0,
  );

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-4 py-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
          {parsed.title || "Practice Quiz"}
        </span>
        <span className="text-xs font-medium text-foreground-muted">
          Score: {correctCount}/{questions.length}
        </span>
      </div>
      <div className="divide-y divide-border p-4 space-y-4">
        {questions.map((q, qIdx) => {
          const selected = answers[qIdx];
          const hasAnswered = selected !== undefined;
          return (
            <div key={qIdx} className="pt-3 first:pt-0 space-y-2.5">
              <p className="text-sm font-medium text-foreground">
                {qIdx + 1}. {q.question}
              </p>
              <div className="grid gap-1.5">
                {q.options.map((opt, oIdx) => {
                  const isSelected = selected === oIdx;
                  const isCorrect = q.answerIndex === oIdx;
                  let cls = "border-border bg-surface hover:bg-surface-muted text-foreground";
                  if (hasAnswered) {
                    if (isCorrect) {
                      cls = "border-success bg-success/10 text-success font-medium";
                    } else if (isSelected) {
                      cls = "border-danger bg-danger/10 text-danger";
                    }
                  }
                  return (
                    <button
                      key={oIdx}
                      type="button"
                      disabled={hasAnswered}
                      onClick={() => setAnswers((prev) => ({ ...prev, [qIdx]: oIdx }))}
                      className={`w-full text-left rounded-lg border px-3 py-2 text-xs transition-colors cursor-pointer disabled:cursor-default ${cls}`}
                    >
                      {opt}
                    </button>
                  );
                })}
              </div>
              {hasAnswered && q.explanation && (
                <p className="rounded-lg bg-surface-muted/60 px-3 py-2 text-xs text-foreground-muted">
                  {q.explanation}
                </p>
              )}
            </div>
          );
        })}
      </div>
      {answeredCount === questions.length && (
        <div className="border-t border-border bg-surface-muted/30 px-4 py-2 text-xs font-medium text-foreground">
          Completed! You scored {correctCount} out of {questions.length}.
        </div>
      )}
    </div>
  );
};

/* ── Interactive Flashcards ──────────────────────────────────────────────── */

export const FlashcardsBlock: React.FC<{ code: string }> = ({ code }) => {
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);

  const parsed = useMemo(() => {
    try {
      return JSON.parse(code) as {
        title?: string;
        cards?: { front: string; back: string }[];
      };
    } catch {
      return null;
    }
  }, [code]);

  const cards = parsed?.cards || [];
  if (!parsed || cards.length === 0) {
    return (
      <pre className="my-3 overflow-x-auto rounded-xl border border-border bg-surface-muted/55 p-3 text-xs">
        <code>{code}</code>
      </pre>
    );
  }

  const safeIdx = Math.min(index, cards.length - 1);
  const card = cards[safeIdx];

  return (
    <div className="my-3.5 overflow-hidden rounded-xl border border-border bg-surface shadow-xs">
      <div className="flex items-center justify-between border-b border-border bg-surface-muted/50 px-4 py-2.5">
        <span className="text-xs font-semibold uppercase tracking-wider text-foreground">
          {parsed.title || "Flashcards"}
        </span>
        <span className="text-xs text-foreground-muted">
          Card {safeIdx + 1} of {cards.length}
        </span>
      </div>
      <div className="p-4 space-y-3">
        <button
          type="button"
          onClick={() => setFlipped((f) => !f)}
          className="w-full min-h-28 rounded-xl border border-border bg-surface-muted/40 p-5 text-center transition-colors hover:bg-surface-muted/70 cursor-pointer"
        >
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-primary">
            {flipped ? "Answer (click to flip)" : "Prompt (click to reveal)"}
          </p>
          <p className="text-sm font-medium text-foreground">{flipped ? card.back : card.front}</p>
        </button>
        <div className="flex items-center justify-between">
          <button
            type="button"
            disabled={safeIdx === 0}
            onClick={() => {
              setIndex((i) => Math.max(0, i - 1));
              setFlipped(false);
            }}
            className="rounded-lg border border-border px-3 py-1 text-xs font-medium text-foreground hover:bg-surface-muted disabled:opacity-40 cursor-pointer"
          >
            Previous
          </button>
          <button
            type="button"
            disabled={safeIdx >= cards.length - 1}
            onClick={() => {
              setIndex((i) => Math.min(cards.length - 1, i + 1));
              setFlipped(false);
            }}
            className="rounded-lg border border-border px-3 py-1 text-xs font-medium text-foreground hover:bg-surface-muted disabled:opacity-40 cursor-pointer"
          >
            Next
          </button>
        </div>
      </div>
    </div>
  );
};
