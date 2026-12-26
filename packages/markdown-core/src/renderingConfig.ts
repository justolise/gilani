import { groupPracticeCallouts } from "./groupPracticeCallouts.ts";
import { preprocessLatex } from "./latexPreprocessor.ts";
import { healStreamingMarkdown } from "./streamingAutoHealer.ts";

export type MarkdownContentKind = "tutor" | "quiz" | "notes" | "planner" | "general";

export type MarkdownCodeBlockKind =
  | "quiz"
  | "flashcards"
  | "html-preview"
  | "mermaid"
  | "smiles"
  | "graph"
  | "geometry"
  | "fbd"
  | "circuit"
  | "svg"
  | "math"
  | "code";

export const MARKDOWN_KATEX_OPTIONS = {
  throwOnError: false,
  strict: false,
  trust: false,
  macros: {
    // Core mathematics & calculus
    "\\vec": "\\overrightarrow{#1}",
    "\\unit": "\\mathrm{#1}",
    "\\degree": "^\\circ",
    "\\celsius": "^\\circ\\mathrm{C}",
    "\\mol": "\\mathrm{mol}",
    "\\diff": "\\mathrm{d}",
    "\\pdiff": "\\partial",
    "\\dv": "\\frac{\\mathrm{d}#1}{\\mathrm{d}#2}",
    "\\pdv": "\\frac{\\partial #1}{\\partial #2}",
    "\\abs": "\\left\\lvert #1 \\right\\rvert",
    "\\norm": "\\left\\lVert #1 \\right\\rVert",
    "\\qty": "\\left(#1\\right)",
    "\\N": "\\mathbb{N}",
    "\\Z": "\\mathbb{Z}",
    "\\Q": "\\mathbb{Q}",
    "\\R": "\\mathbb{R}",
    "\\C": "\\mathbb{C}",

    // Physics & engineering (mechanics, EM, quantum, thermo, electronics)
    "\\bra": "\\langle #1 \\vert",
    "\\ket": "\\vert #1 \\rangle",
    "\\braket": "\\langle #1 \\vert #2 \\rangle",
    "\\ev": "\\left\\langle #1 \\right\\rangle",
    "\\grad": "\\nabla",
    "\\curl": "\\nabla \\times",
    "\\laplacian": "\\nabla^2",
    "\\SI": "#1\\,\\mathrm{#2}",
    "\\si": "\\mathrm{#1}",
    "\\ohm": "\\Omega",
    "\\micro": "\\mu",
    "\\angstrom": "\\text{\\AA}",

    // Statistics, data science, economics, business & finance
    "\\E": "\\mathbb{E}",
    "\\Prob": "\\mathbb{P}",
    "\\Var": "\\operatorname{Var}",
    "\\Cov": "\\operatorname{Cov}",
    "\\Corr": "\\operatorname{Corr}",
    "\\SD": "\\operatorname{SD}",
    "\\SE": "\\operatorname{SE}",
    "\\Bias": "\\operatorname{Bias}",
    "\\MSE": "\\operatorname{MSE}",
    "\\RMSE": "\\operatorname{RMSE}",
    "\\argmax": "\\operatorname*{arg\\,max}",
    "\\argmin": "\\operatorname*{arg\\,min}",
    "\\plim": "\\operatorname*{plim}",
    "\\ind": "\\mathbf{1}",
    "\\iid": "\\overset{\\text{i.i.d.}}{\\sim}",
    "\\NPV": "\\operatorname{NPV}",
    "\\IRR": "\\operatorname{IRR}",
    "\\PV": "\\operatorname{PV}",
    "\\FV": "\\operatorname{FV}",
    "\\PMT": "\\operatorname{PMT}",
    "\\WACC": "\\operatorname{WACC}",
    "\\ROI": "\\operatorname{ROI}",
    "\\ROE": "\\operatorname{ROE}",

    // Chemistry, biology, agriculture & medical sciences
    "\\pH": "\\operatorname{pH}",
    "\\pOH": "\\operatorname{pOH}",
    "\\pKa": "\\mathrm{p}K_a",
    "\\pKb": "\\mathrm{p}K_b",
  },
};

export const MARKDOWN_CODE_LANGUAGES: Record<string, MarkdownCodeBlockKind> = {
  quiz: "quiz",
  flashcards: "flashcards",
  "html-preview": "html-preview",
  mermaid: "mermaid",
  smiles: "smiles",
  smi: "smiles",
  molecule: "smiles",
  "chemistry:molecule": "smiles",
  "function-plot": "graph",
  plot: "graph",
  graph: "graph",
  "maths:graph": "graph",
  geometry: "geometry",
  "maths:geometry": "geometry",
  fbd: "fbd",
  "physics:fbd": "fbd",
  circuit: "circuit",
  "physics:circuit": "circuit",
  svg: "svg",
  diagram: "svg",
  math: "math",
  maths: "math",
  matrix: "math",
  "maths:matrix": "math",
  latex: "math",
  tex: "math",
};

export type MarkdownFencedCalloutKind =
  "DEFINITION" | "EXAMPLE" | "WARNING" | "TIP" | "SUMMARY" | "PRACTICE";

export const MARKDOWN_FENCED_CALLOUTS: Record<string, MarkdownFencedCalloutKind> = {
  definition: "DEFINITION",
  example: "EXAMPLE",
  "worked-example": "EXAMPLE",
  warning: "WARNING",
  "common-mistake": "WARNING",
  tip: "TIP",
  "study-tip": "TIP",
  summary: "SUMMARY",
  practice: "PRACTICE",
};

export function resolveMarkdownFencedCallout(language: string): MarkdownFencedCalloutKind | null {
  return MARKDOWN_FENCED_CALLOUTS[language.trim().toLowerCase()] ?? null;
}

export const MARKDOWN_CALLOUT_TYPES = [
  "NOTE",
  "TIP",
  "HINT",
  "IMPORTANT",
  "WARNING",
  "CAUTION",
  "WATCHOUT",
  "DEFINITION",
  "EXAMPLE",
  "FORMULA",
  "SUMMARY",
  "PRACTICE",
  "PRACTICE_GROUP",
  "STEP",
] as const;

export const MARKDOWN_CALLOUT_LABELS: Record<string, string> = {
  DEFINITION: "Definition",
  EXAMPLE: "Worked Example",
  FORMULA: "Formula",
  TIP: "Study Tip",
  HINT: "Hint",
  WARNING: "Common Mistake / Watch Out",
  WATCHOUT: "Watch Out",
  CAUTION: "Caution",
  IMPORTANT: "Key Point",
  SUMMARY: "Summary",
  PRACTICE: "Practice Questions",
  PRACTICE_GROUP: "Practice Questions",
  STEP: "Step",
  NOTE: "Note",
};

export function resolveMarkdownCodeBlock(language: string): MarkdownCodeBlockKind {
  return MARKDOWN_CODE_LANGUAGES[language.trim().toLowerCase()] ?? "code";
}

export function isMarkdownCalloutType(value: string): boolean {
  return (MARKDOWN_CALLOUT_TYPES as readonly string[]).includes(value.trim().toUpperCase());
}

export const MERMAID_DIAGRAM_PATTERN =
  /^\s*(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gantt|pie|gitGraph|journey|quadrantChart|timeline|xychart-beta|block-beta|mindmap)\b/;

export function hasComplexInlineLatex(text: string): boolean {
  return (
    /\$[^$\n]+\$/.test(text) ||
    /\\\([\s\S]+?\\\)|\\\[[\s\S]+?\\\]/.test(text) ||
    /\\begin\{[a-zA-Z*]+\}/.test(text) ||
    /\\ce\{/.test(text) ||
    /\\pu\{/.test(text) ||
    /\\(frac|dfrac|tfrac|cfrac|sqrt|binom|mathbb|overline|underline|vec|hat|bar|dot)\b/.test(
      text,
    ) ||
    /\\(det|sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|log|ln|lg|lim|sum|int|iint|iiint|oint|prod|partial|nabla|implies|iff|therefore|because)\b/.test(
      text,
    ) ||
    /\\(leq|geq|neq|leqslant|geqslant|leqq|geqq|le|ge|ne|approx|equiv|simeq|cong|propto|ll|gg|subseteq|supseteq|subset|supset|in|notin|cup|cap|emptyset|forall|exists|times|div|pm|mp|cdot)\b/.test(
      text,
    )
  );
}

/**
 * Returns true only for inline text that genuinely benefits from full KaTeX layout
 * (stacked fractions, surds/roots, integrals, summations, limits, logs/trig with
 * subscripts/powers, matrices, chemistry `\ce{...}`, accents, or display math).
 * Simple symbols like `$x$` or `x \le 5` render instantly via native text/Unicode.
 */
export function needsRichKatexRendering(text: string): boolean {
  return (
    /\$\$[\s\S]+?\$\$|\\\[[\s\S]+?\\\]/.test(text) ||
    /\\begin\{[a-zA-Z*]+\}/.test(text) ||
    /\\(?:ce|pu|frac|dfrac|tfrac|cfrac|sqrt|binom|dv|pdv|abs|norm|bra|ket|braket|ev|SI|si|overline|underline|vec|hat|bar|dot|mathbb|mathcal|operatorname|overset|underset)\s*(?:\{|\[)/.test(
      text,
    ) ||
    /\\(?:int|iint|iiint|oint|sum|prod|coprod|lim|partial|nabla|diff|pdiff|laplacian)\b/.test(
      text,
    ) ||
    /\\(?:log|ln|lg|sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh)(?:_|\^|\s*\{)/.test(
      text,
    ) ||
    /\$[^$\n]*(?:\\(?:frac|dfrac|tfrac|sqrt|int|sum|prod|lim|log|ln|sin|cos|tan|theta|partial|nabla|ce|binom|dv|pdv|bra|ket|SI|E|Var|Cov|Prob|pH|pKa|left|right|overline|vec|hat|bar|matrix|pmatrix|bmatrix|cases))[^$\n]*\$/.test(
      text,
    )
  );
}

/**
 * Convert stray HTML formatting tags emitted by LLMs (`<h4>`, `<br>`, `<b>`, `<i>`, `<p>`, etc.)
 * into clean Markdown while preserving fenced code/svg/html-preview blocks and inline code spans.
 */
export function normalizeHtmlTagsToMarkdown(content: string): string {
  if (!content || !/<\/?[a-zA-Z]/.test(content)) return content;

  const lines = content.replace(/\r\n?/g, "\n").split("\n");
  const out: string[] = [];
  let inFence = false;
  let fenceMarker = "";

  const convertLine = (line: string): string => {
    // Protect inline code spans `` `...` ``
    const codeSpans: string[] = [];
    const protectedLine = line.replace(/`[^`\n]+`/g, (m) => {
      const token = `@@HTML_CSPAN_${codeSpans.length}@@`;
      codeSpans.push(m);
      return token;
    });

    const isTableLine = /^\s*\|.*\|\s*$/.test(protectedLine);

    const res = protectedLine
      // Handle both proper `<h4>...</h4>` and malformed `<h4>...<h4>`
      .replace(/<h([1-6])\b[^>]*>([\s\S]*?)<\/?h\1\s*>/gi, (_, lvl: string, inner: string) => {
        const cleanInner = inner.replace(/<br\s*\/?>/gi, " ").trim();
        return cleanInner ? `${"#".repeat(Number(lvl))} ${cleanInner}` : "";
      })
      .replace(/<br\s*\/?>/gi, isTableLine ? " " : "\n")
      .replace(/<hr\s*\/?>/gi, "\n---\n")
      .replace(/<(?:strong|b)\b[^>]*>([\s\S]*?)<\/(?:strong|b)>/gi, "**$1**")
      .replace(/<(?:em|i)\b[^>]*>([\s\S]*?)<\/(?:em|i)>/gi, "*$1*")
      .replace(/<(?:del|s|strike)\b[^>]*>([\s\S]*?)<\/(?:del|s|strike)>/gi, "~~$1~~")
      .replace(/<li\b[^>]*>([\s\S]*?)<\/li>/gi, "- $1\n")
      .replace(
        /<\/?(?:h[1-6]|p|div|span|ul|ol|li|strong|b|em|i|u|del|s|strike|sub|sup)\b[^>]*>/gi,
        "",
      );

    return res.replace(/@@HTML_CSPAN_(\d+)@@/g, (_, idx: string) => codeSpans[Number(idx)] ?? "");
  };

  for (const line of lines) {
    const fenceMatch = /^\s*(`{3,}|~{3,})/.exec(line);
    if (fenceMatch) {
      const marker = fenceMatch[1];
      if (!inFence) {
        inFence = true;
        fenceMarker = marker[0];
      } else if (marker[0] === fenceMarker) {
        inFence = false;
        fenceMarker = "";
      }
      out.push(line);
      continue;
    }

    if (inFence) {
      out.push(line);
    } else {
      out.push(convertLine(line));
    }
  }

  return out.join("\n");
}

/** One normalization entry point used by tutor, quiz, notes, and planner content. */
export function prepareMarkdownContent(
  content: string,
  options: { streaming?: boolean; kind?: MarkdownContentKind } = {},
): string {
  const { streaming = false, kind = "general" } = options;
  const healed = streaming ? healStreamingMarkdown(content) : content;
  const htmlClean = normalizeHtmlTagsToMarkdown(healed);
  const normalized = preprocessLatex(htmlClean).replace(
    /\^\s*(?:°|\{\s*\\circ\s*\}|\\circ\b|\\?degrees?\b)/gi,
    "°",
  );
  return kind === "tutor" ? groupPracticeCallouts(normalized) : normalized;
}
