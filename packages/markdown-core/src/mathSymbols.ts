/**
 * Shared Unicode conversion for LaTeX math, comparison, set-theory, logic,
 * calculus, geometry, Greek, arrow, and chemistry commands.
 * Used as the native/fallback renderer and for bare LaTeX commands outside `$...$`.
 */

const SUPERSCRIPTS: Record<string, string> = {
  "0": "⁰",
  "1": "¹",
  "2": "²",
  "3": "³",
  "4": "⁴",
  "5": "⁵",
  "6": "⁶",
  "7": "⁷",
  "8": "⁸",
  "9": "⁹",
  "+": "⁺",
  "-": "⁻",
  "=": "⁼",
  "(": "⁽",
  ")": "⁾",
  a: "ᵃ",
  b: "ᵇ",
  c: "ᶜ",
  d: "ᵈ",
  e: "ᵉ",
  f: "ᶠ",
  g: "ᵍ",
  h: "ʰ",
  i: "ⁱ",
  j: "ʲ",
  k: "ᵏ",
  l: "ˡ",
  m: "ᵐ",
  n: "ⁿ",
  o: "ᵒ",
  p: "ᵖ",
  r: "ʳ",
  s: "ˢ",
  t: "ᵗ",
  u: "ᵘ",
  v: "ᵛ",
  w: "ʷ",
  x: "ˣ",
  y: "ʸ",
  z: "ᶻ",
};

const SUBSCRIPTS: Record<string, string> = {
  "0": "₀",
  "1": "₁",
  "2": "₂",
  "3": "₃",
  "4": "₄",
  "5": "₅",
  "6": "₆",
  "7": "₇",
  "8": "₈",
  "9": "₉",
  "+": "₊",
  "-": "₋",
  "=": "₌",
  "(": "₍",
  ")": "₎",
  a: "ₐ",
  e: "ₑ",
  h: "ₕ",
  i: "ᵢ",
  j: "ⱼ",
  k: "ₖ",
  l: "ₗ",
  m: "ₘ",
  n: "ₙ",
  o: "ₒ",
  p: "ₚ",
  r: "ᵣ",
  s: "ₛ",
  t: "ₜ",
  u: "ᵤ",
  v: "ᵥ",
  x: "ₓ",
};

function toSuper(s: string): string {
  return s
    .split("")
    .map((c) => SUPERSCRIPTS[c] ?? c)
    .join("");
}

function toSub(s: string): string {
  return s
    .split("")
    .map((c) => SUBSCRIPTS[c] ?? c)
    .join("");
}

/** Longest-first command map so prefixes never clobber longer commands (e.g. \leq before \le). */
const SYMBOL_ENTRIES: Array<[string, string]> = [
  // Comparison & relation operators
  ["leqslant", "⩽"],
  ["geqslant", "⩾"],
  ["leqq", "≦"],
  ["geqq", "≧"],
  ["nleq", "≰"],
  ["ngeq", "≱"],
  ["notin", "∉"],
  ["subseteqq", "⫅"],
  ["supseteqq", "⫆"],
  ["subseteq", "⊆"],
  ["supseteq", "⊇"],
  ["subsetneq", "⊊"],
  ["supsetneq", "⊋"],
  ["nsubseteq", "⊈"],
  ["nsupseteq", "⊉"],
  ["subset", "⊂"],
  ["supset", "⊃"],
  ["approx", "≈"],
  ["simeq", "≃"],
  ["equiv", "≡"],
  ["not\\equiv", "≢"],
  ["cong", "≅"],
  ["ncong", "≇"],
  ["propto", "∝"],
  ["asymp", "≍"],
  ["doteq", "≐"],
  ["neq", "≠"],
  ["leq", "≤"],
  ["geq", "≥"],
  ["ne", "≠"],
  ["le", "≤"],
  ["ge", "≥"],
  ["ll", "≪"],
  ["gg", "≫"],
  ["lt", "<"],
  ["gt", ">"],
  ["sim", "∼"],

  // Arithmetic & binary operators
  ["times", "×"],
  ["cdot", "·"],
  ["div", "÷"],
  ["pm", "±"],
  ["mp", "∓"],
  ["oplus", "⊕"],
  ["otimes", "⊗"],
  ["circ", "°"],
  ["degree", "°"],
  ["bullet", "•"],
  ["star", "⋆"],
  ["ast", "∗"],

  // Arrows & logic
  ["rightleftharpoons", "⇌"],
  ["longleftrightarrow", "⟷"],
  ["Longleftrightarrow", "⟺"],
  ["longrightarrow", "⟶"],
  ["Longrightarrow", "⟹"],
  ["longleftarrow", "⟵"],
  ["Longleftarrow", "⟸"],
  ["leftrightarrow", "↔"],
  ["Leftrightarrow", "⇔"],
  ["rightarrow", "→"],
  ["Rightarrow", "⇒"],
  ["leftarrow", "←"],
  ["Leftarrow", "⇐"],
  ["uparrow", "↑"],
  ["downarrow", "↓"],
  ["implies", "⇒"],
  ["impliedby", "⇐"],
  ["iff", "⇔"],
  ["mapsto", "↦"],
  ["to", "→"],
  ["therefore", "∴"],
  ["because", "∵"],
  ["forall", "∀"],
  ["exists", "∃"],
  ["nexists", "∄"],
  ["land", "∧"],
  ["lor", "∨"],
  ["neg", "¬"],
  ["lnot", "¬"],
  ["models", "⊨"],
  ["vdash", "⊢"],

  // Set theory
  ["emptyset", "∅"],
  ["varnothing", "∅"],
  ["setminus", "∖"],
  ["union", "∪"],
  ["cup", "∪"],
  ["cap", "∩"],
  ["in", "∈"],
  ["ni", "∋"],
  ["mathbb\\{N\\}", "ℕ"],
  ["mathbb\\{Z\\}", "ℤ"],
  ["mathbb\\{Q\\}", "ℚ"],
  ["mathbb\\{R\\}", "ℝ"],
  ["mathbb\\{C\\}", "ℂ"],
  ["N", "ℕ"],

  // Calculus & analysis
  ["partial", "∂"],
  ["nabla", "∇"],
  ["infty", "∞"],
  ["iint", "∬"],
  ["iiint", "∭"],
  ["oint", "∮"],
  ["int", "∫"],
  ["sum", "∑"],
  ["prod", "∏"],
  ["coprod", "∐"],
  ["dots", "…"],
  ["cdots", "⋯"],
  ["ldots", "…"],
  ["vdots", "⋮"],
  ["ddots", "⋱"],

  // Geometry
  ["triangle", "△"],
  ["angle", "∠"],
  ["measuredangle", "∡"],
  ["parallel", "∥"],
  ["nparallel", "∦"],
  ["perp", "⊥"],
  ["mid", "∣"],
  ["nmid", "∤"],
  ["square", "□"],
  ["prime", "′"],
  ["hbar", "ℏ"],
  ["ell", "ℓ"],
  ["Re", "ℜ"],
  ["Im", "ℑ"],
  ["aleph", "ℵ"],
  ["mol", "mol"],

  // Greek uppercase
  ["Alpha", "Α"],
  ["Beta", "Β"],
  ["Gamma", "Γ"],
  ["Delta", "Δ"],
  ["Epsilon", "Ε"],
  ["Theta", "Θ"],
  ["Lambda", "Λ"],
  ["Xi", "Ξ"],
  ["Pi", "Π"],
  ["Sigma", "Σ"],
  ["Phi", "Φ"],
  ["Psi", "Ψ"],
  ["Omega", "Ω"],

  // Greek lowercase
  ["varepsilon", "ε"],
  ["vartheta", "ϑ"],
  ["varphi", "φ"],
  ["varrho", "ρ"],
  ["alpha", "α"],
  ["beta", "β"],
  ["gamma", "γ"],
  ["delta", "δ"],
  ["epsilon", "ε"],
  ["zeta", "ζ"],
  ["eta", "η"],
  ["theta", "θ"],
  ["iota", "ι"],
  ["kappa", "κ"],
  ["lambda", "λ"],
  ["mu", "μ"],
  ["nu", "ν"],
  ["xi", "ξ"],
  ["pi", "π"],
  ["rho", "ρ"],
  ["sigma", "σ"],
  ["tau", "τ"],
  ["upsilon", "υ"],
  ["phi", "φ"],
  ["chi", "χ"],
  ["psi", "ψ"],
  ["omega", "ω"],
];

// Exclude bare \N which would be too aggressive outside math context; \mathbb{N} is handled explicitly.
const FILTERED_ENTRIES = SYMBOL_ENTRIES.filter(([cmd]) => cmd !== "N");

const COMMAND_MAP = new Map<string, string>(
  FILTERED_ENTRIES.filter(([cmd]) => !cmd.includes("\\")).map(([cmd, sym]) => [cmd, sym]),
);

const PLAIN_COMMANDS = [...COMMAND_MAP.keys()].sort((a, b) => b.length - a.length);
// Use (?![a-zA-Z]) instead of \b because `_` is a word char in JS regex (so \int_0^1 must match).
export const LATEX_SYMBOL_PATTERN = new RegExp(
  `\\\\(${PLAIN_COMMANDS.join("|")})(?![a-zA-Z])`,
  "g",
);

/** Replace bare or wrapped LaTeX comparison/math/Greek/set/logic commands with Unicode symbols. */
export function formatMathSymbols(raw: string): string {
  return raw
    .replace(/\\mathbb\{([NZQRC])\}/g, (_, letter: string) => {
      const map: Record<string, string> = { N: "ℕ", Z: "ℤ", Q: "ℚ", R: "ℝ", C: "ℂ" };
      return map[letter] ?? letter;
    })
    .replace(/\\operatorname\*?\{([^}]+)\}/g, "$1")
    .replace(/\\SI\{([^}]+)\}\{([^}]+)\}/g, "$1 $2")
    .replace(/\\si\{([^}]+)\}/g, "$1")
    .replace(/\\dv\{([^}]+)\}\{([^}]+)\}/g, "(d$1)/(d$2)")
    .replace(/\\pdv\{([^}]+)\}\{([^}]+)\}/g, "(∂$1)/(∂$2)")
    .replace(/\\bra\{([^}]+)\}/g, "⟨$1|")
    .replace(/\\ket\{([^}]+)\}/g, "|$1⟩")
    .replace(/\\braket\{([^}]+)\}\{([^}]+)\}/g, "⟨$1|$2⟩")
    .replace(/\\abs\{([^}]+)\}/g, "|$1|")
    .replace(/\\norm\{([^}]+)\}/g, "‖$1‖")
    .replace(/\\ev\{([^}]+)\}/g, "⟨$1⟩")
    .replace(/\\celsius(?![a-zA-Z])/g, "°C")
    .replace(/\\ohm(?![a-zA-Z])/g, "Ω")
    .replace(/\\micro(?![a-zA-Z])/g, "μ")
    .replace(/\\angstrom(?![a-zA-Z])/g, "Å")
    .replace(/\\grad(?![a-zA-Z])/g, "∇")
    .replace(/\\curl(?![a-zA-Z])/g, "∇ ×")
    .replace(/\\laplacian(?![a-zA-Z])/g, "∇²")
    .replace(/\\Prob(?![a-zA-Z])/g, "ℙ")
    .replace(/\\E(?![a-zA-Z])/g, "𝔼")
    .replace(
      /\\(Var|Cov|Corr|SD|SE|Bias|MSE|RMSE|NPV|IRR|PV|FV|PMT|WACC|ROI|ROE|pH|pOH)(?![a-zA-Z])/g,
      "$1",
    )
    .replace(/\\pKa(?![a-zA-Z])/g, "pKa")
    .replace(/\\pKb(?![a-zA-Z])/g, "pKb")
    .replace(/\\not\s*\\equiv(?![a-zA-Z])/g, "≢")
    .replace(/\\not\s*=/g, "≠")
    .replace(/\\not\s*\\in(?![a-zA-Z])/g, "∉")
    .replace(/\\not\s*\\subset(?![a-zA-Z])/g, "⊄")
    .replace(/\\binom\{([^}]+)\}\{([^}]+)\}/g, "C($1,$2)")
    .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\dfrac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\tfrac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\sqrt\[([^\]]+)\]\{([^}]+)\}/g, (_, n: string, x: string) => `${toSuper(n)}√(${x})`)
    .replace(/\\sqrt\{([^}]+)\}/g, "√($1)")
    .replace(/\\overline\{([^}]+)\}/g, "$1\u0304")
    .replace(/\\bar\{([^}]+)\}/g, "$1\u0304")
    .replace(/\\vec\{([^}]+)\}/g, "$1\u20d7")
    .replace(/\\hat\{([^}]+)\}/g, "$1\u0302")
    .replace(/\\dot\{([^}]+)\}/g, "$1\u0307")
    .replace(/\\text\{([^}]+)\}/g, "$1")
    .replace(/\\textbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathrm\{([^}]+)\}/g, "$1")
    .replace(/\\mathit\{([^}]+)\}/g, "$1")
    .replace(/\\unit\{([^}]+)\}/g, "$1")
    .replace(/\\pu\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
    .replace(LATEX_SYMBOL_PATTERN, (_, cmd: string) => COMMAND_MAP.get(cmd) ?? `\\${cmd}`)
    .replace(
      /\\(det|sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|log|ln|lg|lim|max|min|sup|inf|mod|gcd|lcm)(?![a-zA-Z])/g,
      "$1",
    )
    .replace(/\^\s*(?:°|\{\s*\\circ\s*\}|\\circ\b|\\?degrees?\b)/gi, "°")
    .replace(/\^\{([^}]+)\}/g, (_, g: string) => toSuper(g))
    .replace(/\^([0-9+\-a-pr-z])/g, (_, g: string) => toSuper(g))
    .replace(/_\{([^}]+)\}/g, (_, g: string) => toSub(g))
    .replace(/_([0-9+\-aehijklmnoprstuvx])/g, (_, g: string) => toSub(g));
}

/**
 * Safely convert bare LaTeX comparison/symbol commands outside `$...$` in prose
 * while leaving inline code spans `` `...` `` untouched.
 */
export function replaceBareLatexSymbols(text: string): string {
  const codeSpans: string[] = [];
  const protectedText = text.replace(/`[^`\n]+`/g, (match) => {
    const token = `@@CSPAN_${codeSpans.length}@@`;
    codeSpans.push(match);
    return token;
  });

  const converted = protectedText
    .replace(/\\mathbb\{([NZQRC])\}/g, (_, letter: string) => {
      const map: Record<string, string> = { N: "ℕ", Z: "ℤ", Q: "ℚ", R: "ℝ", C: "ℂ" };
      return map[letter] ?? letter;
    })
    .replace(/\\operatorname\*?\{([^}]+)\}/g, "$1")
    .replace(/\\SI\{([^}]+)\}\{([^}]+)\}/g, "$1 $2")
    .replace(/\\si\{([^}]+)\}/g, "$1")
    .replace(/\\dv\{([^}]+)\}\{([^}]+)\}/g, "(d$1)/(d$2)")
    .replace(/\\pdv\{([^}]+)\}\{([^}]+)\}/g, "(∂$1)/(∂$2)")
    .replace(/\\bra\{([^}]+)\}/g, "⟨$1|")
    .replace(/\\ket\{([^}]+)\}/g, "|$1⟩")
    .replace(/\\braket\{([^}]+)\}\{([^}]+)\}/g, "⟨$1|$2⟩")
    .replace(/\\abs\{([^}]+)\}/g, "|$1|")
    .replace(/\\norm\{([^}]+)\}/g, "‖$1‖")
    .replace(/\\ev\{([^}]+)\}/g, "⟨$1⟩")
    .replace(/\\celsius(?![a-zA-Z])/g, "°C")
    .replace(/\\ohm(?![a-zA-Z])/g, "Ω")
    .replace(/\\micro(?![a-zA-Z])/g, "μ")
    .replace(/\\angstrom(?![a-zA-Z])/g, "Å")
    .replace(/\\grad(?![a-zA-Z])/g, "∇")
    .replace(/\\curl(?![a-zA-Z])/g, "∇ ×")
    .replace(/\\laplacian(?![a-zA-Z])/g, "∇²")
    .replace(/\\Prob(?![a-zA-Z])/g, "ℙ")
    .replace(/\\E(?![a-zA-Z])/g, "𝔼")
    .replace(
      /\\(Var|Cov|Corr|SD|SE|Bias|MSE|RMSE|NPV|IRR|PV|FV|PMT|WACC|ROI|ROE|pH|pOH)(?![a-zA-Z])/g,
      "$1",
    )
    .replace(/\\pKa(?![a-zA-Z])/g, "pKa")
    .replace(/\\pKb(?![a-zA-Z])/g, "pKb")
    .replace(/\\binom\{([^}]+)\}\{([^}]+)\}/g, "C($1,$2)")
    .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\dfrac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\tfrac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\sqrt\[([^\]]+)\]\{([^}]+)\}/g, (_, n: string, x: string) => `${toSuper(n)}√(${x})`)
    .replace(/\\sqrt\{([^}]+)\}/g, "√($1)")
    .replace(/\\not\s*\\equiv(?![a-zA-Z])/g, "≢")
    .replace(/\\not\s*=/g, "≠")
    .replace(/\\not\s*\\in(?![a-zA-Z])/g, "∉")
    .replace(/\\not\s*\\subset(?![a-zA-Z])/g, "⊄")
    .replace(LATEX_SYMBOL_PATTERN, (_, cmd: string) => COMMAND_MAP.get(cmd) ?? `\\${cmd}`)
    .replace(
      /\b(log)_([0-9aehijklmnoprstuvx])\b/g,
      (_, fn: string, base: string) => `${fn}${toSub(base)}`,
    )
    .replace(
      /([A-Za-z0-9)\]])\^([0-9yxtne])\b/g,
      (_, base: string, exp: string) => `${base}${toSuper(exp)}`,
    );

  return converted.replace(/@@CSPAN_(\d+)@@/g, (_, idx: string) => codeSpans[Number(idx)] ?? "");
}

/**
 * Convert AI Markdown/LaTeX output into clean, natural plain text for Text-to-Speech
 * by dropping visual-only diagram/code blocks, converting math/chem to readable text,
 * and stripping Markdown punctuation and URLs.
 */
export function formatTextForSpeech(markdown: string): string {
  if (!markdown) return "";
  const withoutVisualBlocks = markdown.replace(
    /```(svg|diagram|mermaid|graph|function-plot|plot|maths:graph|geometry|maths:geometry|fbd|physics:fbd|circuit|physics:circuit|smiles|smi|molecule|chemistry:molecule|quiz|flashcards|html-preview|[\w:-]*)\n[\s\S]*?```/gi,
    (_, lang: string) => {
      const lower = (lang || "").toLowerCase();
      if (
        [
          "svg",
          "diagram",
          "mermaid",
          "graph",
          "function-plot",
          "plot",
          "maths:graph",
          "geometry",
          "maths:geometry",
          "fbd",
          "physics:fbd",
          "circuit",
          "physics:circuit",
          "smiles",
          "smi",
          "molecule",
          "chemistry:molecule",
          "html-preview",
        ].includes(lower)
      ) {
        return " ";
      }
      if (lower === "quiz" || lower === "flashcards") return " ";
      return " ";
    },
  );

  return formatMathSymbols(
    withoutVisualBlocks
      .replace(/\[([^\]]+)\]\(https?:\/\/[^\s)]+\)/g, "$1")
      .replace(/^\s*>\s*\[![A-Za-z_]+\]\s*/gm, "")
      .replace(/\[![A-Za-z_]+\]\s*/g, "")
      .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
      .replace(/\\([*_~])/g, "$1"),
  )
    .replace(/[`*_#$>]/g, " ")
    .replace(/^\s*[-*+]\s+/gm, "")
    .replace(/\s+/g, " ")
    .replace(/\s+([.,!?;:])/g, "$1")
    .trim();
}
