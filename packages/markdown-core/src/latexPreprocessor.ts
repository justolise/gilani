/* eslint-disable no-useless-escape, no-control-regex */
// Map of digit → Unicode subscript character
const SUBSCRIPT: Record<string, string> = {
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
};

const SUPERSCRIPT_MAP: Record<string, string> = {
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
};

function stripLatexInMermaid(text: string): string {
  let out = text
    .replace(/\$\$([\s\S]*?)\$\$/g, "$1")
    .replace(/\$([^$]+)\$/g, "$1")
    .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
    .replace(/\\pu\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
    .replace(/\\text\{([^{}]*)\}/g, "$1")
    .replace(/\\mathrm\{([^{}]*)\}/g, "$1")
    .replace(/\\mathbf\{([^{}]*)\}/g, "$1")
    .replace(/\\rightarrow|\\longrightarrow|\\to/g, "→")
    .replace(/\\leftarrow|\\longleftarrow/g, "←")
    .replace(/\\rightleftharpoons/g, "⇌")
    .replace(/\\Delta/g, "Δ")
    .replace(/\\circ/g, "°")
    .replace(/\^\{([0-9+\-]+)\}/g, (_, g: string) =>
      g
        .split("")
        .map((c) => SUPERSCRIPT_MAP[c] ?? c)
        .join(""),
    )
    .replace(/\^([0-9+\-])/g, (_, c: string) => SUPERSCRIPT_MAP[c] ?? c)
    .replace(/_\{([0-9+\-]+)\}/g, (_, g: string) =>
      g
        .split("")
        .map((c) => SUBSCRIPT[c] ?? c)
        .join(""),
    )
    .replace(/_([0-9])/g, (_, c: string) => SUBSCRIPT[c] ?? c);
  // Strip any stray braces left over from nested TeX
  out = out.replace(/\\([a-zA-Z]+)/g, "$1");
  return out;
}

// Converts chemical formulas to Unicode subscripts so Mermaid renders them
// correctly as plain text inside SVG nodes.
export function formatChemFormulas(text: string): string {
  return stripLatexInMermaid(text).replace(/\b([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*)+)\b/g, (word) => {
    if (/^([A-Z][a-z]?\d*)+$/.test(word) && /\d/.test(word)) {
      return word.replace(/\d/g, (d) => SUBSCRIPT[d] ?? d);
    }
    return word;
  });
}

// Mermaid's flowchart parser treats "(" inside a [...] node label or an
// unquoted subgraph title / edge label as a syntax error, which breaks parsing
// unless quoted. AI-generated diagrams often include parentheses or \ce{...} in labels.
export function sanitizeMermaidLabels(code: string): string {
  const wrap = (id: string, label: string, open: string, close: string) => {
    const trimmed = label.trim();
    const alreadyQuoted = /^".*"$/.test(trimmed);
    if (alreadyQuoted) {
      const inner = formatChemFormulas(trimmed.slice(1, -1)).replace(/"/g, "'");
      return `${id}${open}"${inner}"${close}`;
    }

    // Apply Unicode subscript formatting and strip LaTeX/chemistry commands
    const formatted = formatChemFormulas(label);
    // Quote the label if it contains parentheses, special chars, or was changed by formatting
    if (/[(){}$\\/+]/.test(formatted) || formatted !== label) {
      return `${id}${open}"${formatted.replace(/"/g, "'")}"${close}`;
    }
    return `${id}${open}${formatted}${close}`;
  };

  let sgIndex = 0;
  // Pre-clean standalone \ce{...} / $...$ in quoted labels or edge labels before node matching
  const normalized = code.replace(/\r\n/g, "\n");

  // Quote unquoted subgraph titles that contain spaces or special chars like (C2H4)
  const withSubgraphs = normalized.replace(
    /^([ \t]*subgraph[ \t]+)(.+)$/gm,
    (_m, prefix: string, rest: string) => {
      const trimmed = rest.trim();
      // Already `id [Title]`, `id["Title"]`, or `"Title"`
      if (/^[A-Za-z0-9_-]+\s*\[/.test(trimmed)) {
        return `${prefix}${trimmed}`;
      }
      if (/^".*"$/.test(trimmed)) {
        const inner = formatChemFormulas(trimmed.slice(1, -1)).replace(/"/g, "'");
        return `${prefix}"${inner}"`;
      }
      // Single-word identifier without special characters (e.g. `subgraph cluster1`)
      if (/^[A-Za-z0-9_-]+$/.test(trimmed)) {
        return `${prefix}${trimmed}`;
      }
      sgIndex += 1;
      const formatted = formatChemFormulas(trimmed).replace(/"/g, "'");
      return `${prefix}sg_${sgIndex}["${formatted}"]`;
    },
  );

  // Quote edge labels `|...|` (even if already quoted, clean \ce inside)
  const withEdges = withSubgraphs.replace(/\|([^|\n]+)\|/g, (_m, label: string) => {
    const trimmed = label.trim();
    const isQuoted = /^".*"$/.test(trimmed);
    const inner = isQuoted ? trimmed.slice(1, -1) : trimmed;
    const formatted = formatChemFormulas(inner);
    if (isQuoted || /[():/+\\$]/.test(formatted) || formatted !== inner) {
      return `|"${formatted.replace(/"/g, "'")}"|`;
    }
    return `|${formatted}|`;
  });

  return withEdges
    .replace(/(\b[A-Za-z0-9_]+)\[([^[\]`]*)\]/g, (_m, id, label) => wrap(id, label, "[", "]"))
    .replace(/(\b[A-Za-z0-9_]+)\{([^{}`"]*)\}/g, (_m, id, label) => wrap(id, label, "{", "}"));
}

// JS blocklist (avoid auto-wrapping these as formulas)
const JS_BLOCKLIST = new Set([
  "React",
  "ReactDOM",
  "TypeScript",
  "JavaScript",
  "NextJS",
  "NodeJS",
  "Props",
  "State",
  "Ref",
  "Context",
  "Provider",
  "Consumer",
  "Promise",
  "Boolean",
  "String",
  "Number",
  "Object",
  "Array",
  "HTML",
  "CSS",
  "JSON",
  "XML",
  "API",
  "URL",
  "DOM",
  "BOM",
  "NaN",
  "Infinity",
  "undefined",
  "null",
  "true",
  "false",
]);

const PHYSICS_UNITS = [
  "m/s\\^2",
  "m/s",
  "km/h",
  "km/s",
  "mol/L",
  "g/mol",
  "kg/mol",
  "kJ/mol",
  "J/mol",
  "eV",
  "MeV",
  "GeV",
  "°C",
  "°F",
  "°K",
  "K",
  "atm",
  "Pa",
  "kPa",
  "MPa",
  "GPa",
  "bar",
  "mmHg",
  "torr",
  "N",
  "kN",
  "MN",
  "J",
  "kJ",
  "MJ",
  "W",
  "kW",
  "MW",
  "V",
  "mV",
  "A",
  "mA",
  "Ω",
  "Hz",
  "kHz",
  "MHz",
  "GHz",
  "m",
  "km",
  "cm",
  "mm",
  "μm",
  "nm",
  "pm",
  "fm",
  "kg",
  "g",
  "mg",
  "μg",
  "lb",
  "oz",
  "s",
  "ms",
  "μs",
  "ns",
  "min",
  "h",
  "d",
  "yr",
  "C",
  "mC",
  "μC",
  "F",
  "mF",
  "μF",
  "H",
  "mH",
  "T",
  "Wb",
  "lm",
  "lx",
  "Bq",
  "Gy",
  "Sv",
  "kat",
  "mol",
  "mmol",
];

export const MATH_MACROS: Record<string, string> = {
  "\\vec": "\\overrightarrow{#1}",
  "\\unit": "\\mathrm{#1}",
  "\\degree": "^\\circ",
  "\\mol": "\\mathrm{mol}",
  "\\kJ": "\\mathrm{kJ}",
  "\\atm": "\\mathrm{atm}",
  "\\N": "\\mathbb{N}",
  "\\Z": "\\mathbb{Z}",
  "\\Q": "\\mathbb{Q}",
  "\\R": "\\mathbb{R}",
  "\\C": "\\mathbb{C}",
  "\\diff": "\\mathrm{d}",
  "\\pdiff": "\\partial",
};

/**
 * Repair pmatrix/bmatrix blocks where the AI omitted \\ row separators.
 */
export function repairMatrix(math: string): string {
  // Recover a common generation typo: a matrix closer emitted as `\\end{pmatrix}`.
  // The LaTeX row break is `\\\\`, but the environment closer is `\\end{...}`.
  const normalized = math.replace(/\\\\end\{([bBpvV]?matrix)\}/g, "\\end{$1}");
  return normalized.replace(
    /(\\begin\{[bBpvV]?matrix\})([ \t\S]*?)(\\end\{[bBpvV]?matrix\})/g,
    (_m, open, inner, close) => {
      if (inner.includes("\\\\")) return _m;

      if (inner.includes("&")) {
        const fixed = inner.replace(
          /([0-9a-zA-Z}\])\|])[ \t]+(-?[0-9\\-])/g,
          (_match: string, end: string, start: string) => `${end} \\\\ ${start}`,
        );
        return `${open}${fixed}${close}`;
      }

      const trimmed = inner.trim();
      const tokens = trimmed.split(/[ \t]+/).filter(Boolean);
      if (tokens.length > 1 && /^[\d.+\-\\a-zA-Z{}^_ ]+$/.test(trimmed)) {
        return `${open} ${tokens.join(" \\\\ ")} ${close}`;
      }

      return _m;
    },
  );
}

/**
 * KaTeX does not implement \multicolumn. Keep the cell contents and discard
 * only the unsupported span/alignment arguments so the array remains valid.
 */
function repairUnsupportedMulticolumn(math: string): string {
  let output = "";
  let cursor = 0;

  const readGroup = (source: string, start: number): { value: string; end: number } | null => {
    if (source[start] !== "{") return null;
    let depth = 0;
    for (let index = start; index < source.length; index += 1) {
      if (source[index] === "\\") {
        index += 1;
        continue;
      }
      if (source[index] === "{") depth += 1;
      if (source[index] === "}") {
        depth -= 1;
        if (depth === 0) return { value: source.slice(start + 1, index), end: index + 1 };
      }
    }
    return null;
  };

  while (cursor < math.length) {
    const commandStart = math.indexOf("\\multicolumn", cursor);
    if (commandStart < 0) {
      output += math.slice(cursor);
      break;
    }

    const boundary = math[commandStart + "\\multicolumn".length];
    if (boundary && /[A-Za-z]/.test(boundary)) {
      output += math.slice(cursor, commandStart + 1);
      cursor = commandStart + 1;
      continue;
    }

    let position = commandStart + "\\multicolumn".length;
    const groups: string[] = [];
    let valid = true;
    for (let index = 0; index < 3; index += 1) {
      while (/\s/.test(math[position] ?? "")) position += 1;
      const group = readGroup(math, position);
      if (!group) {
        valid = false;
        break;
      }
      groups.push(group.value);
      position = group.end;
    }

    if (!valid) {
      output += math.slice(cursor, commandStart + 1);
      cursor = commandStart + 1;
      continue;
    }

    output += math.slice(cursor, commandStart) + "{" + groups[2] + "}";
    cursor = position;
  }

  return output;
}

/**
 * Repairs AI-generated table math when the array wrapper is incomplete.
 *
 * KaTeX requires \hline and column separators (&) to be inside an array.
 * Some generated accounting tables include the closing \end{array} but omit
 * the opening \begin{array}{...}. We infer the column count conservatively
 * and leave unrelated or ambiguous environments untouched.
 */
export function repairIncompleteLatexArray(math: string): string | null {
  if (!math.includes("\\hline") || !math.includes("&")) return null;

  const normalizedMath = repairUnsupportedMulticolumn(math).replace(
    /\\textcurrency\b/g,
    "\\text{KES}",
  );
  const beginCount = (math.match(/\\begin\s*\{array\}/g) ?? []).length;
  const endCount = (math.match(/\\end\s*\{array\}/g) ?? []).length;

  // Never guess how to repair nested, duplicated, or otherwise unbalanced arrays.
  if (beginCount > 1 || endCount > 1) return null;
  if (beginCount === 1 && endCount === 1) {
    return normalizedMath === math ? null : normalizedMath;
  }

  // Do not rewrite content belonging to another LaTeX environment.
  if (/\\(?:begin|end)\s*\{(?!array\})[^}]+\}/.test(math)) return null;

  const rows = math.split(/\\\\/g);
  let columnCount = 0;

  for (const row of rows) {
    const content = row
      .replace(/\\begin\s*\{array\}(?:\s*\{[^}]*\})?/g, "")
      .replace(/\\end\s*\{array\}/g, "")
      .replace(/\\hline/g, "")
      .trim();
    if (!content) continue;

    let braceDepth = 0;
    let separators = 0;
    for (const character of content) {
      if (character === "{") braceDepth += 1;
      else if (character === "}") braceDepth = Math.max(0, braceDepth - 1);
      else if (character === "&" && braceDepth === 0) separators += 1;
    }

    const spans = [...content.matchAll(/\\multicolumn\s*\{(\d+)\}/g)].reduce(
      (total, match) => total + Math.max(0, Number(match[1]) - 1),
      0,
    );
    columnCount = Math.max(columnCount, separators + 1 + spans);
  }

  // A table needs at least two columns; cap inference to avoid pathological output.
  if (columnCount < 2 || columnCount > 16) return null;

  const body = normalizedMath.trim();
  const opening = beginCount === 0 ? "\\begin{array}{l" + "r".repeat(columnCount - 1) + "}\n" : "";
  const closing = endCount === 0 ? "\n\\end{array}" : "";

  return opening + body + closing;
}
function normalizeUnseparatedLatexArrayRows(math: string): string {
  if (!math.includes("\\hline") || math.includes("\\\\")) return math;
  const lines = math.split(/\r?\n/);
  const rows = lines.filter((line) => line.includes("&")).length;
  if (rows < 1) return math;

  return lines
    .map((line) => {
      const trimmed = line.trim();
      if (!trimmed || !trimmed.includes("&") || /\\\\\s*$/.test(trimmed)) return line;
      return line.replace(/\s*$/, " " + "\\".repeat(2));
    })
    .join("\n");
}

/**
 * Recover accounting tables that the model mistakenly wraps in a generic
 * fenced code block. Only promote a block when it contains a clear
 * LaTeX array signature; ordinary code fences remain untouched.
 */
function repairMisfencedLatexTables(markdown: string): string {
  return markdown.replace(
    /(^|\n)(?:\*\*code\*\*[ \t]*\r?\n)?([\x60]{3}(?:code|latex|tex|math)[ \t]*\r?\n)([\s\S]*?)(\r?\n[\x60]{3}[ \t]*)(?=\r?\n|$)/gi,
    (_match, leading: string, _opening: string, body: string) => {
      const hlineIndex = body.indexOf("\\hline");
      if (hlineIndex < 0 || !body.includes("&")) return _match;

      const endMatch = /\\end\s*\{array\}/.exec(body.slice(hlineIndex));
      if (!endMatch) return _match;

      const beginIndex = body.lastIndexOf("\\begin{array}", hlineIndex);
      let tableStart = beginIndex >= 0 ? beginIndex : hlineIndex;
      const displayStart = body.lastIndexOf("$$", hlineIndex);
      if (
        displayStart >= 0 &&
        displayStart > tableStart - 3 &&
        body.slice(displayStart, tableStart).trim() === "$$"
      ) {
        tableStart = displayStart;
      }

      let tableEnd = hlineIndex + endMatch.index + endMatch[0].length;
      const trailingClose = /^\s*\$\$/.exec(body.slice(tableEnd));
      if (trailingClose) tableEnd += trailingClose[0].length;

      let table = body.slice(tableStart, tableEnd).trim();
      table = table.replace(/^\$\$\s*/, "").replace(/\s*\$\$$/, "");
      table = normalizeUnseparatedLatexArrayRows(table);
      table = repairIncompleteLatexArray(table) ?? table;

      const prefix = body.slice(0, tableStart).replace(/\\*\\*code\\*\\*\\s*$/i, "");
      const suffix = body.slice(tableEnd);
      return leading + prefix + "$$\n" + table + "\n$$" + suffix;
    },
  );
}

/**
 * Recover accounting arrays emitted as bare LaTeX text rather than inside a
 * Markdown math block. This runs only on prose segments; ordinary fenced code
 * examples are left untouched.
 */
function repairBareLatexTables(markdown: string): string {
  const segments = markdown.split(/(\x60{3}[\s\S]*?\x60{3})/g);

  return segments
    .map((segment, index) => {
      if (index % 2 === 1) return segment;

      return segment.replace(
        /(^|\n)([ \t]*(?:(?:code|latex|tex|math)[ \t]*\r?\n(?:[ \t]*\r?\n)+)?(?:\$\$\s*\r?\n)?[ \t]*\\hline[\s\S]*?\\end\s*\{array\}[ \t]*(?:\$\$)?)(?=\r?\n|$)/gi,
        (_match, leading: string, source: string) => {
          let table = source
            .replace(/^[ \t]*(?:code|latex|tex|math)[ \t]*\r?\n(?:[ \t]*\r?\n)+/i, "")
            .trim()
            .replace(/^\$\$\s*/, "")
            .replace(/\s*\$\$/, "");
          if (!table.includes("&")) return _match;

          table = normalizeUnseparatedLatexArrayRows(table);
          table = repairIncompleteLatexArray(table) ?? table;
          const displayDelimiter = String.fromCharCode(36).repeat(2);
          return leading + displayDelimiter + "\n" + table + "\n" + displayDelimiter;
        },
      );
    })
    .join("");
}

/**
 * Preprocesses raw AI markdown for LaTeX, mhchem, callouts, and math formats.
 */
export function preprocessLatex(raw: string): string {
  if (!raw || typeof raw !== "string") return raw;

  let s = raw;

  // Repair bare prose tables first; then recover tables inside recognised code fences.
  s = repairBareLatexTables(s);
  s = repairMisfencedLatexTables(s);

  // ── Step -1: Convert hallucinated code blocks to blockquotes ────────────────
  s = s.replace(/```(?:practice|question)\n([\s\S]*?)```/gi, (_, content) => {
    return (
      "> [!PRACTICE]\n" +
      content
        .split("\n")
        .map((l: string) => `> ${l}`)
        .join("\n")
    );
  });
  s = s.replace(/```(?:study-tip|tip)\n([\s\S]*?)```/gi, (_, content) => {
    return (
      "> [!TIP]\n" +
      content
        .split("\n")
        .map((l: string) => `> ${l}`)
        .join("\n")
    );
  });

  // ── Step 0: Repair broken blockquotes ──────────────────────────────────────
  s = s.replace(/^\[!PRACTICE\]/gim, "> [!PRACTICE]");
  s = s.replace(/\n>\s*\n> \[!PRACTICE\]/gim, "\n\n> [!PRACTICE]");

  // Protect fenced code before touching backslashes or math delimiters.
  const fenceCount = (s.match(/\x60{3}/g) || []).length;
  if (fenceCount % 2 !== 0) return s;

  const FENCE_TOKEN = "\x00FENCE\x00";
  const fenceBlocks: string[] = [];
  s = s.replace(/\x60{3}[\s\S]*?\x60{3}/g, (m) => {
    fenceBlocks.push(m);
    return FENCE_TOKEN;
  });

  const INLINE_CODE_TOKEN = "\x00ICODE\x00";
  const inlineCodeBlocks: string[] = [];
  s = s.replace(/\x60[^\x60\n]+\x60/g, (m) => {
    inlineCodeBlocks.push(m);
    return INLINE_CODE_TOKEN;
  });

  const LINK_TOKEN = "\x00LINK\x00";
  const linkBlocks: string[] = [];
  s = s.replace(/\[([^\]]+)\]\(([^)]+)\)/g, (m) => {
    linkBlocks.push(m);
    return LINK_TOKEN;
  });

  // Repair control-character mangling only in ordinary Markdown text.
  s = s
    .replace(/[\x00-\x1F]rac/g, "\\frac")
    .replace(/[\x00-\x1F]imes/g, "\\times")
    .replace(/[\x00-\x1F]egin/g, "\\begin")
    .replace(/[\x00-\x1F]end/g, "\\end")
    .replace(/[\x00-\x1F]pm/g, "\\pm")
    .replace(/[\x00-\x1F]cdot/g, "\\cdot")
    .replace(/[\x00-\x1F]sqrt/g, "\\sqrt")
    .replace(/[\x00-\x1F]ext/g, "\\text")
    .replace(/[\x00-\x1F]left/g, "\\left")
    .replace(/[\x00-\x1F]right/g, "\\right")
    .replace(/[\x00-\x1F]ce\b/g, "\\ce");

  // Repair bare aligned blocks that lost their opening $$\begin{aligned}
  s = s.replace(/(?:^|\n)((?:[^\n&=]*&=[^\n]*\n)+)\s*\\end\{aligned\}\s*\$\$/g, (m, body) =>
    m.includes("\\begin{aligned}") ? m : `\n$$\n\\begin{aligned}\n${body}\\end{aligned}\n$$`,
  );

  // Repair bare aligned blocks that lost their opening $$\begin{aligned}
  s = s.replace(
    /(?:^|\n)(?:[ \t]*code[ \t]*\r?\n(?:[ \t]*\r?\n)*)?((?:[^\n&=]*&=[^\n]*\n)+)\s*\\end\{aligned\}\s*\$\$/g,
    (m, body) =>
      m.includes("\\begin{aligned}") ? m : `\n$$\n\\begin{aligned}\n${body}\\end{aligned}\n$$`,
  );

  const mathBlocks: string[] = [];
  const storeMathBlock = (value: string) => "\x00MATH_" + (mathBlocks.push(value) - 1) + "\x00";

  // Preserve existing inline/display math and convert escaped delimiters safely.
  s = s.replace(/\$\$[\s\S]*?\$\$/g, storeMathBlock);
  s = s.replace(/\$(?!\s)[^\$\n]*?(?<!\s)\$/g, storeMathBlock);
  s = s.replace(/\\\[\s*([\s\S]*?)\s*\\\]/g, (_m, inner) =>
    storeMathBlock("$$\n" + inner.trim() + "\n$$"),
  );
  s = s.replace(/\\\(\s*([\s\S]*?)\s*\\\)/g, (_m, inner) =>
    storeMathBlock("$" + inner.trim() + "$"),
  );

  // Structured AI fields (especially quiz options) sometimes contain bare
  // matrix environments. Normalize their closers, repair rows, and wrap them.
  s = s.replace(/\\\\end\{([bBpvV]?matrix)\}/g, "\\end{$1}");
  s = s.replace(
    /(^|\s)((?:[A-Za-z][A-Za-z0-9_]*\s*=\s*)?)(\\begin\{(pmatrix|bmatrix|Bmatrix|vmatrix|Vmatrix|matrix|smallmatrix|array|cases|aligned|alignedat|gathered|gather|equation\*?|split)\}[\s\S]*?\\end\{\4\})/gm,
    (_match, leading: string, assignment: string, environment: string) => {
      const matrixFixed = repairMatrix(environment);
      const arrayFixed = repairIncompleteLatexArray(matrixFixed) ?? matrixFixed;
      return leading + storeMathBlock("$$\n" + assignment + arrayFixed + "\n$$");
    },
  );

  // Wrap standalone, un-delimited LaTeX expressions as a whole. This avoids
  // nested dollar signs around commands such as \frac containing \sqrt.
  s = s.replace(
    /(^|\n)([ \t]*)([^\n]+)(?=\n|$)/g,
    (_match, separator: string, indent: string, line: string) => {
      const trimmed = line.trim();
      if (
        !trimmed ||
        trimmed.includes("$") ||
        /^[#>|]/.test(trimmed) ||
        /^(?:[-*+]|\d+[.)])\s/.test(trimmed) ||
        trimmed.includes("|")
      ) {
        return separator + indent + line;
      }
      const command =
        /\\(?:frac|dfrac|tfrac|sqrt|sum|int|prod|lim|alpha|beta|gamma|theta|pi|sin|cos|tan|cdot|times|pm|leq|geq|neq|approx|infty|mathrm|mathbf|mathbb|vec)\b/;
      if (!command.test(trimmed)) return separator + indent + line;
      const withoutCommands = trimmed
        .replace(/\\[A-Za-z]+/g, " ")
        .replace(/\\text\{[^{}]*\}/g, " ");
      if (/[A-Za-z]{3,}/.test(withoutCommands)) return separator + indent + line;
      return separator + indent + storeMathBlock("$" + trimmed + "$");
    },
  );

  // Strip line-break artifacts from plain text only; code and math are protected.
  s = s.replace(/^[ \t]*\\\\[ \t]*$/gm, "");
  s = s.replace(/ \\\\\\\\ /g, "\n");

  // ── Step 6: \ce chemical notation (mhchem) ───────────────────────────────
  s = s.replace(/(^|[^a-zA-Z\\])ce\s*\{((?:[^{}]|\{[^{}]*\})+)\}/g, "$1\\ce{$2}");
  s = s.replace(/\\ce([A-Z][A-Za-z0-9^_+\-]*)/g, "\\ce{$1}");
  s = s.replace(/\\ce\s+([A-Za-z][A-Za-z0-9^_+\-]*)/g, "\\ce{$1}");
  s = s.replace(/(?<!\$)\\ce\{((?:[^{}]|\{[^{}]*\})+)\}(?!\$)/g, "$\\ce{$1}$");

  // Common maths commands
  s = s.replace(/\\xrightarrow\{([^}]*(?:\{[^}]*\}[^}]*)*)\}/g, "$\\xrightarrow{$1}$");
  s = s.replace(/\\xleftarrow\{([^}]*(?:\{[^}]*\}[^}]*)*)\}/g, "$\\xleftarrow{$1}$");
  s = s.replace(/\\overset\{([^}]+)\}\{([^}]+)\}/g, "$\\overset{$1}{$2}$");
  s = s.replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "$\\frac{$1}{$2}$");

  // Numbers before \text{}
  s = s.replace(/(\d+(?:\.\d+)?)\s*\\text\{([^}]+)\}/g, "$$$1 \\text{$2}$$");
  s = s.replace(/\\text\{([^}]+)\}/g, "$\\text{$1}$");

  s = s.replace(/\\sqrt\{([^}]+)\}/g, "$\\sqrt{$1}$");
  s = s.replace(/\\times\b/g, "$\\times$");
  s = s.replace(/\\cdot\b/g, "$\\cdot$");
  s = s.replace(/\\pm\b/g, "$\\pm$");
  s = s.replace(/\\rightarrow\b/g, "$\\rightarrow$");
  s = s.replace(/\\leftarrow\b/g, "$\\leftarrow$");
  s = s.replace(/\\longrightarrow\b/g, "$\\longrightarrow$");
  s = s.replace(/\\leftrightarrow\b/g, "$\\leftrightarrow$");

  // ── Step 7: Auto-detect chemical formulas ────────────────────────────────
  s = s.replace(
    /\b([A-Z][a-z]?\d*(?:[A-Z][a-z]?\d*){1,}(?:\([A-Z][a-z]?\d*\)\d*)*)(?=\s|$|[^a-zA-Z])/g,
    (_m, formula) => {
      if (!/\d/.test(formula)) return formula;
      if (JS_BLOCKLIST.has(formula)) return formula;
      const elementCount = (formula.match(/[A-Z]/g) || []).length;
      if (elementCount < 2) return formula;
      return `$\\ce{${formula}}$`;
    },
  );

  // ── Step 8: Arrow shorthand ───────────────────────────────────────────────
  s = s.replace(/(\s)(->|-->|<->|<=>)(\s)/g, (_m, pre, arrow, post) => {
    const map: Record<string, string> = {
      "->": "$\\rightarrow$",
      "-->": "$\\longrightarrow$",
      "<->": "$\\leftrightarrow$",
      "<=>": "$\\rightleftharpoons$",
    };
    return `${pre}${map[arrow]}${post}`;
  });

  // ── Step 9: Physics units ─────────────────────────────────────────────────
  const unitPattern = PHYSICS_UNITS.join("|");
  s = s.replace(
    new RegExp(`\\b(\\d+(?:\\.\\d+)?)\\s*(${unitPattern})\\b`, "g"),
    (_m, num, unit) => {
      const latexUnit = unit.replace(/\\?\^(\d)/g, "^{$1}").replace(/°/g, "^\\circ ");
      return `$${num} \\text{${latexUnit}}$`;
    },
  );

  // Clean up stray LaTeX thin spaces outside math mode
  s = s.replace(/\\,/g, " ");

  // ── Step 10: Make plain-text URLs clickable ───────────────────────────────
  s = s.replace(
    /(?<![\[(!`]|https?:\/\/)\b((?:www\.)?[a-zA-Z0-9-]{2,}(?:\.[a-zA-Z]{2,}){1,}(?:\/[^\s,)"'<>]*)?)/g,
    (_m, url) => {
      if (!url.includes(".") || url.match(/^(\d+\.)+\d+$/)) return _m;
      if (/^\d/.test(url)) return _m;
      const href = url.startsWith("http") ? url : `https://${url}`;
      return `[${url}](${href})`;
    },
  );

  // ── Step 11: Format MCQ choices and list items ───────────────────────────
  // Split inline choices only when a line contains multiple sequential choices (e.g. A) ... B) ...)
  const rawLines = s.split("\n");
  const processedLines: string[] = [];

  for (let line of rawLines) {
    const hasSequentialChoices =
      /(?:\(?A\)|\bA[\.\:\)]|\[A\])\s+.*?(?:\(?B\)|\bB[\.\:\)]|\[B\])/i.test(line);

    if (hasSequentialChoices) {
      line = line.replace(
        /(\s+)(?=(?:[\-\*]\s+)?(?:\(?[A-D]\)|\b[A-D][\.\:\)]|\[[A-D]\])\s+)/gi,
        "\n",
      );
    }
    processedLines.push(line);
  }
  s = processedLines.join("\n");

  // Ensure choices under numbered question list items stay indented inside the <li>
  const lines = s.split("\n");
  const outLines: string[] = [];
  let inNumberedItem = false;

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];

    if (/^\s*\d+\.\s+/.test(line)) {
      inNumberedItem = true;
      outLines.push(line);
      continue;
    }

    const choiceMatch = line.match(
      /^\s*(?:[\-\*]\s+)?(?:\(([A-D])\)|([A-D])[\.\:\)]|\[([A-D])\])\s+(.*)$/i,
    );
    if (choiceMatch) {
      const letter = (choiceMatch[1] || choiceMatch[2] || choiceMatch[3]).toUpperCase();
      const rest = choiceMatch[4];
      if (inNumberedItem) {
        // Indent 3 spaces so CommonMark keeps it inside the parent <li>
        outLines.push(`   - **${letter})** ${rest}`);
      } else {
        outLines.push(`- **${letter})** ${rest}`);
      }
      continue;
    }

    if (line.trim() === "") {
      if (i + 1 < lines.length && /^\s*\d+\.\s+/.test(lines[i + 1])) {
        inNumberedItem = false;
      }
    } else if (!/^\s{2,}/.test(line)) {
      inNumberedItem = false;
    }

    outLines.push(line);
  }
  s = outLines.join("\n");

  // Split inline sub-questions only when a line has sequential subparts (e.g. a) ... b) ...)
  s = s.replace(
    /^([^\n]*?(?:\(a\)|(?:\s|^)a\))\s+[^\n]*?)\s+(?=(?:\([b-d]\)|[b-d]\))\s+)/gim,
    "$1\n   ",
  );

  // Restore protected blocks
  s = s.replace(/\x00MATH_(\d+)\x00/g, (_, idx) => {
    const math = repairMatrix(mathBlocks[Number(idx)] ?? "");
    // Apply array compatibility repairs to the final extracted math block too.
    // Misfenced accounting tables can bypass the earlier recovery path.
    return repairIncompleteLatexArray(math) ?? math;
  });
  s = s.replace(new RegExp(INLINE_CODE_TOKEN, "g"), () => inlineCodeBlocks.shift()!);
  s = s.replace(new RegExp(FENCE_TOKEN, "g"), () => fenceBlocks.shift()!);
  s = s.replace(new RegExp(LINK_TOKEN, "g"), () => linkBlocks.shift()!);

  return s;
}
