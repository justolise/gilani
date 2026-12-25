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
    "\\vec": "\\overrightarrow{#1}",
    "\\unit": "\\mathrm{#1}",
    "\\degree": "^\\circ",
    "\\mol": "\\mathrm{mol}",
    "\\diff": "\\mathrm{d}",
    "\\pdiff": "\\partial",
    "\\N": "\\mathbb{N}",
    "\\Z": "\\mathbb{Z}",
    "\\Q": "\\mathbb{Q}",
    "\\R": "\\mathbb{R}",
    "\\C": "\\mathbb{C}",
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
    /\\begin\{[a-zA-Z*]+\}/.test(text) ||
    /\\ce\{/.test(text) ||
    /\\frac\{/.test(text) ||
    /\\dfrac\{/.test(text) ||
    /\\sqrt\{/.test(text) ||
    /\\binom\{/.test(text) ||
    /\\mathbb\{/.test(text) ||
    /\\(det|implies|iff|therefore|because|sum|int|iint|oint|prod|lim|partial|nabla)\b/.test(text) ||
    /\\(leq|geq|neq|leqslant|geqslant|leqq|geqq|le|ge|ne|approx|equiv|simeq|cong|propto|ll|gg|subseteq|supseteq|subset|supset|in|notin|cup|cap|emptyset|forall|exists|times|div|pm|mp|cdot)\b/.test(
      text,
    )
  );
}

/** One normalization entry point used by tutor, quiz, notes, and planner content. */
export function prepareMarkdownContent(
  content: string,
  options: { streaming?: boolean; kind?: MarkdownContentKind } = {},
): string {
  const { streaming = false, kind = "general" } = options;
  const healed = streaming ? healStreamingMarkdown(content) : content;
  const normalized = preprocessLatex(healed).replace(/(\d+)\s*\^\s*°/g, "$1°");
  return kind === "tutor" ? groupPracticeCallouts(normalized) : normalized;
}
