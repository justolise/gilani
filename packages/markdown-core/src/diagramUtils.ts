import { compileMathExpression } from "./safeMathExpression.ts";

export function escapeDiagramHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * Strip LaTeX `\ce{...}` / `$...$` wrappers inside Mermaid node labels so Mermaid
 * does not throw syntax errors on chemical equations.
 */
export function prepareMermaidSource(raw: string): string {
  const cleanChem = (body: string) =>
    body
      .replace(/<=>|<->/g, "⇌")
      .replace(/->|\\rightarrow|\\to/g, "→")
      .replace(/<-|\\leftarrow/g, "←")
      .replace(/\^\{([^}]+)\}/g, "^$1")
      .replace(/_\{([^}]+)\}/g, "$1")
      .replace(/\s*\+\s*/g, " + ")
      .trim();

  return raw
    .trim()
    .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, (_, body: string) => cleanChem(body))
    .replace(/\\pu\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
    .replace(/\$\\rightarrow\$/g, "-->")
    .replace(/\$\\to\$/g, "-->")
    .replace(/\$\\leftarrow\$/g, "<--")
    .replace(/\$\\leftrightarrow\$/g, "<-->");
}

const SVG_TAGS = new Set([
  "svg",
  "g",
  "path",
  "circle",
  "ellipse",
  "rect",
  "line",
  "polyline",
  "polygon",
  "text",
  "tspan",
  "defs",
  "marker",
  "lineargradient",
  "radialgradient",
  "stop",
  "clippath",
  "mask",
  "pattern",
  "title",
  "desc",
]);

const SVG_ATTRIBUTES = new Set([
  "xmlns",
  "viewbox",
  "width",
  "height",
  "x",
  "y",
  "x1",
  "y1",
  "x2",
  "y2",
  "cx",
  "cy",
  "r",
  "rx",
  "ry",
  "dx",
  "dy",
  "d",
  "points",
  "fill",
  "fill-opacity",
  "fill-rule",
  "stroke",
  "stroke-width",
  "stroke-opacity",
  "stroke-linecap",
  "stroke-linejoin",
  "stroke-dasharray",
  "opacity",
  "transform",
  "text-anchor",
  "dominant-baseline",
  "font-size",
  "font-weight",
  "font-family",
  "offset",
  "stop-color",
  "stop-opacity",
  "gradientunits",
  "gradienttransform",
  "markerwidth",
  "markerheight",
  "refx",
  "refy",
  "orient",
  "marker-start",
  "marker-mid",
  "marker-end",
  "clip-path",
  "mask",
  "id",
  "role",
  "aria-label",
]);

/** Allowlist-only SVG sanitizer. Scripts, event handlers, styles and all URLs are discarded. */
export function sanitizeSvg(raw: string): string {
  if (raw.length > 100_000) return "";
  // Strip harmless XML prolog and comments first so AI-generated SVGs with
  // `<?xml ...?>` or `<!-- label -->` are not rejected outright.
  const withoutProlog = raw
    .replace(/^\s*<\?xml\b[^>]*\?>\s*/i, "")
    .replace(/<!--[\s\S]*?-->/g, "")
    .trim();
  // Still block DTD/entity declarations (<!DOCTYPE, <!ENTITY, etc.) and other PIs.
  if (!withoutProlog || /<!|<\?/i.test(withoutProlog)) return "";
  return withoutProlog.replace(
    /<\/?([a-zA-Z][\w:-]*)\b([^>]*)>/g,
    (tag, rawName: string, rawAttrs: string) => {
      const name = rawName.toLowerCase();
      if (!SVG_TAGS.has(name)) return "";
      if (tag.startsWith("</")) return `</${name}>`;
      const attributes: string[] = [];
      const pattern = /([:\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/g;
      let match: RegExpExecArray | null;
      while ((match = pattern.exec(rawAttrs)) !== null) {
        const key = match[1].toLowerCase();
        if (!SVG_ATTRIBUTES.has(key)) continue;
        const value = match[2] ?? match[3] ?? match[4] ?? "";
        if (/^(?:href|xlink:href|src|style|on[a-z]+)$/i.test(key)) continue;
        if (key === "id" && !/^[a-zA-Z0-9_.:-]{1,80}$/.test(value)) continue;
        if (key === "fill" || key === "stroke" || key === "stop-color") {
          if (
            !/^(?:none|currentColor|transparent|#[0-9a-f]{3,8}|[a-z]{1,24}|rgba?\(\s*[\d.\s,%]+\)|url\(#[a-zA-Z0-9_.:-]+\))$/i.test(
              value,
            )
          ) {
            continue;
          }
        } else if (key === "d" || key === "points" || key === "transform") {
          if (!/^[a-zA-Z0-9.,()\s+\-]*$/.test(value)) continue;
        } else if (key !== "aria-label" && key !== "role" && key !== "font-family") {
          if (!/^[a-zA-Z0-9.,%#()\s+\-]*$/.test(value)) continue;
        }
        attributes.push(`${key}="${escapeDiagramHtml(value)}"`);
      }
      const suffix = /\/\s*>$/.test(tag) ? " />" : ">";
      return `<${name}${attributes.length ? " " + attributes.join(" ") : ""}${suffix}`;
    },
  );
}

const HTML_TAGS = new Set([
  "div",
  "span",
  "p",
  "br",
  "hr",
  "strong",
  "em",
  "b",
  "i",
  "u",
  "h1",
  "h2",
  "h3",
  "h4",
  "ul",
  "ol",
  "li",
  "table",
  "thead",
  "tbody",
  "tr",
  "th",
  "td",
  "code",
  "pre",
  "blockquote",
  "small",
  "sup",
  "sub",
]);

/** Allowlist-only HTML sanitizer for `html-preview` blocks (scripts, styles, iframes, and URLs stripped). */
export function sanitizeHtml(raw: string): string {
  if (raw.length > 100_000) return "";
  let stripped = raw;
  let previous: string;
  do {
    previous = stripped;
    stripped = stripped
      .replace(
        /<(script|style|iframe|object|embed|svg|math|form|input|button)\b[^>]*>[\s\S]*?<\/\1>/gi,
        "",
      )
      .replace(
        /<(script|style|iframe|object|embed|link|meta|base|form|input|button)\b[^>]*\/?>/gi,
        "",
      )
      .replace(/<!--[\s\S]*?-->/g, "")
      .replace(/<\/?([a-zA-Z][\w:-]*)\b([^>]*)>/g, (tag, rawName: string) => {
        const name = rawName.toLowerCase();
        if (!HTML_TAGS.has(name)) return "";
        if (tag.startsWith("</")) return `</${name}>`;
        return /\/\s*>$/.test(tag) ? `<${name} />` : `<${name}>`;
      });
  } while (stripped !== previous);
  return stripped;
}

export interface FunctionGraphTheme {
  gridColor: string;
  axisColor: string;
  labelColor: string;
  palette?: string[];
}

export interface FunctionGraphResult {
  svg: string;
  legend: Array<{ label: string; color: string }>;
}

/** Safe recursive-descent evaluator for 1D mathematical expressions in `x`. */
export function compileGraphExpression(expr?: string): ((x: number) => number) | null {
  if (!expr) return null;
  const normalized = String(expr)
    .replace(/(\d)\s*(x\b|\()/gi, "$1*$2")
    .replace(/\)\s*(\(|x\b|\d)/gi, ")*$1");
  return compileMathExpression(normalized);
}

interface RawGraphSeries {
  expr?: string;
  fn?: string;
  points?: Array<[number, number]>;
  color?: string;
  label?: string;
}

interface RawGraphSpec {
  functions?: RawGraphSeries[];
  data?: RawGraphSeries[];
  expr?: string;
  points?: Array<{ x: number; y: number; label?: string }>;
  xAxis?: { domain?: [number, number]; label?: string };
  yAxis?: { domain?: [number, number]; label?: string };
  xMin?: number;
  xMax?: number;
  yMin?: number;
  yMax?: number;
}

/** Generate a theme-aware SVG plot for `graph` / `function-plot` specs (supporting `fn`, `expr`, and `points`). */
export function renderFunctionGraphSvg(
  source: string,
  theme: FunctionGraphTheme,
): FunctionGraphResult {
  let spec: RawGraphSpec;
  try {
    spec = JSON.parse(source) as RawGraphSpec;
  } catch {
    spec = { functions: [{ expr: source.trim() }] };
  }

  let series: RawGraphSeries[] = [];
  if (spec && Array.isArray(spec.functions)) {
    series = spec.functions;
  } else if (spec && Array.isArray(spec.data)) {
    series = spec.data.map((d) => ({
      expr: d.expr || d.fn,
      points: d.points,
      color: d.color,
      label: d.label,
    }));
  } else if (spec && spec.expr) {
    series = [{ expr: spec.expr }];
  }
  series = series.slice(0, 12);

  let xMin = Number((spec?.xAxis?.domain ? spec.xAxis.domain[0] : spec?.xMin) ?? -10);
  let xMax = Number((spec?.xAxis?.domain ? spec.xAxis.domain[1] : spec?.xMax) ?? 10);
  let yMin = Number((spec?.yAxis?.domain ? spec.yAxis.domain[0] : spec?.yMin) ?? -10);
  let yMax = Number((spec?.yAxis?.domain ? spec.yAxis.domain[1] : spec?.yMax) ?? 10);
  if (!Number.isFinite(xMin)) xMin = -10;
  if (!Number.isFinite(xMax) || xMax <= xMin) xMax = xMin + 20;
  if (!Number.isFinite(yMin)) yMin = -10;
  if (!Number.isFinite(yMax) || yMax <= yMin) yMax = yMin + 20;

  const W = 340;
  const H = 248;
  const padL = 40;
  const padR = 16;
  const padT = 16;
  const padB = 34;
  const plotW = W - padL - padR;
  const plotH = H - padT - padB;
  const palette = theme.palette ?? ["#d4754a", "#38bdf8", "#34d399", "#a78bfa", "#f472b6"];

  const sx = (x: number) => padL + ((x - xMin) / (xMax - xMin)) * plotW;
  const sy = (y: number) => padT + plotH - ((y - yMin) / (yMax - yMin)) * plotH;
  const fmtTick = (v: number) =>
    Math.abs(v) >= 100 || Number.isInteger(v) ? String(Math.round(v)) : v.toFixed(1);

  let svg = `<svg viewBox="0 0 ${W} ${H}">`;
  svg += `<rect x="${padL}" y="${padT}" width="${plotW}" height="${plotH}" fill="none" stroke="${theme.gridColor}" />`;

  for (let gi = 1; gi < 4; gi++) {
    const gx = padL + (gi / 4) * plotW;
    const gy = padT + (gi / 4) * plotH;
    svg += `<line x1="${gx}" y1="${padT}" x2="${gx}" y2="${padT + plotH}" stroke="${theme.gridColor}" stroke-dasharray="3,3" />`;
    svg += `<line x1="${padL}" y1="${gy}" x2="${padL + plotW}" y2="${gy}" stroke="${theme.gridColor}" stroke-dasharray="3,3" />`;
  }

  for (let ti = 0; ti <= 4; ti++) {
    const xv = xMin + (ti / 4) * (xMax - xMin);
    const yv = yMin + (ti / 4) * (yMax - yMin);
    svg += `<text x="${sx(xv)}" y="${padT + plotH + 13}" font-size="9.5" fill="${theme.axisColor}" text-anchor="middle">${fmtTick(xv)}</text>`;
    svg += `<text x="${padL - 5}" y="${sy(yv) + 3}" font-size="9.5" fill="${theme.axisColor}" text-anchor="end">${fmtTick(yv)}</text>`;
  }

  if (spec?.xAxis?.label) {
    svg += `<text x="${padL + plotW / 2}" y="${H - 4}" font-size="10.5" font-weight="600" fill="${theme.labelColor}" text-anchor="middle">${escapeDiagramHtml(spec.xAxis.label)}</text>`;
  }
  if (spec?.yAxis?.label) {
    svg += `<text x="11" y="${padT + plotH / 2}" font-size="10.5" font-weight="600" fill="${theme.labelColor}" text-anchor="middle" transform="rotate(-90 11 ${padT + plotH / 2})">${escapeDiagramHtml(spec.yAxis.label)}</text>`;
  }

  if (xMin <= 0 && xMax >= 0) {
    const x0 = sx(0);
    svg += `<line x1="${x0}" y1="${padT}" x2="${x0}" y2="${padT + plotH}" stroke="${theme.axisColor}" stroke-width="1.2"/>`;
  }
  if (yMin <= 0 && yMax >= 0) {
    const y0 = sy(0);
    svg += `<line x1="${padL}" y1="${y0}" x2="${padL + plotW}" y2="${y0}" stroke="${theme.axisColor}" stroke-width="1.2"/>`;
  }

  const legend: Array<{ label: string; color: string }> = [];
  series.forEach((item, idx) => {
    const requestedColor = String(item.color || "");
    const col = /^#[0-9a-fA-F]{3,8}$/.test(requestedColor)
      ? requestedColor
      : palette[idx % palette.length];
    const label = String(item.label || item.expr || `Series ${idx + 1}`);
    legend.push({ label, color: col });

    if (Array.isArray(item.points) && item.points.length > 0) {
      let pd = "";
      item.points.forEach((pt, pi) => {
        if (
          Array.isArray(pt) &&
          pt.length >= 2 &&
          Number.isFinite(pt[0]) &&
          Number.isFinite(pt[1])
        ) {
          const ppx = sx(Number(pt[0])).toFixed(1);
          const ppy = sy(Number(pt[1])).toFixed(1);
          pd += `${pi === 0 ? "M " : " L "}${ppx} ${ppy}`;
          svg += `<circle cx="${ppx}" cy="${ppy}" r="3" fill="${col}" />`;
        }
      });
      if (pd) svg += `<path d="${pd}" fill="none" stroke="${col}" stroke-width="2.2"/>`;
      return;
    }

    const fn = item.expr ? compileGraphExpression(item.expr) : null;
    if (!fn) return;
    let d = "";
    let penDown = false;
    const steps = 160;
    for (let i = 0; i <= steps; i++) {
      const x = xMin + (i / steps) * (xMax - xMin);
      let y: number;
      try {
        y = fn(x);
      } catch {
        y = NaN;
      }
      if (typeof y === "number" && Number.isFinite(y) && y >= yMin - 5 && y <= yMax + 5) {
        const px = sx(x).toFixed(1);
        const py = sy(y).toFixed(1);
        d += `${penDown ? " L " : " M "}${px} ${py}`;
        penDown = true;
      } else {
        penDown = false;
      }
    }
    if (d) svg += `<path d="${d}" fill="none" stroke="${col}" stroke-width="2.2"/>`;
  });

  if (Array.isArray(spec?.points)) {
    spec.points.slice(0, 200).forEach((pt) => {
      if (pt && Number.isFinite(pt.x) && Number.isFinite(pt.y)) {
        const px = sx(pt.x).toFixed(1);
        const py = sy(pt.y).toFixed(1);
        svg += `<circle cx="${px}" cy="${py}" r="3.5" fill="${palette[0]}" />`;
        if (pt.label) {
          svg += `<text x="${px}" y="${Number(py) - 7}" font-size="9.5" font-weight="600" fill="${theme.labelColor}" text-anchor="middle">${escapeDiagramHtml(pt.label)}</text>`;
        }
      }
    });
  }

  svg += "</svg>";
  return { svg, legend };
}
