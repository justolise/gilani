import React, { useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import * as Clipboard from "expo-clipboard";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import { prepareTutorMarkdown } from "@gilaniai/markdown-core";
import { useToast } from "../context/ToastContext";
import {
  isMarkdownTableSeparator,
  parseInlineMarkdown,
  parseListItem,
  parseMarkdownTableRow,
} from "../lib/markdown/markdownUtils.mjs";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";
import { DiagramWebCard } from "./DiagramWebCard";
import { EducationalDiagramCard } from "./EducationalDiagramCard";

interface RichMessageTextProps {
  content: string;
  isUser?: boolean;
  streaming?: boolean;
}

const MERMAID_PATTERN =
  /^\s*(graph|flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gantt|pie|gitGraph|journey|quadrantChart|timeline|xychart-beta|block-beta|mindmap)\b/;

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
  n: "ⁿ",
  i: "ⁱ",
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

/**
 * Format mhchem `\ce{...}` body into readable Unicode chemistry notation
 * for inline `<Text>` rendering (e.g. `2KMnO4 + 16HCl -> 2Mn^2+ + 8H2O`).
 */
function formatChemBody(body: string): string {
  return body
    .replace(/<=>|<->/g, "⇌")
    .replace(/->|\\rightarrow|\\to/g, "→")
    .replace(/<-|\\leftarrow/g, "←")
    .replace(/\^\{([0-9+\-]+)\}/g, (_, g: string) => toSuper(g))
    .replace(/\^([0-9]*[+\-])/g, (_, g: string) => toSuper(g))
    .replace(/_\{([0-9+\-]+)\}/g, (_, g: string) => toSub(g))
    .replace(/([A-Za-z)\]])(\d+)/g, (_, prefix: string, digits: string) => prefix + toSub(digits))
    .replace(/\s*\+\s*/g, " + ");
}

function formatMathText(raw: string): string {
  return raw
    .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, (_, inner: string) => formatChemBody(inner))
    .replace(/\\pu\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, "$1")
    .replace(/\\text\{([^}]+)\}/g, "$1")
    .replace(/\\textbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathrm\{([^}]+)\}/g, "$1")
    .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\sqrt\{([^}]+)\}/g, "√($1)")
    .replace(/\\sum/g, "∑")
    .replace(/\\int/g, "∫")
    .replace(/\\infty/g, "∞")
    .replace(/\\longrightarrow|\\rightarrow|\\to/g, "→")
    .replace(/\\longleftarrow|\\leftarrow/g, "←")
    .replace(/\\rightleftharpoons/g, "⇌")
    .replace(/\\Rightarrow/g, "⇒")
    .replace(/\\times/g, "×")
    .replace(/\\cdot/g, "·")
    .replace(/\\div/g, "÷")
    .replace(/\\pm/g, "±")
    .replace(/\\leq/g, "≤")
    .replace(/\\geq/g, "≥")
    .replace(/\\neq/g, "≠")
    .replace(/\\approx/g, "≈")
    .replace(/\\Delta/g, "Δ")
    .replace(/\\alpha/g, "α")
    .replace(/\\beta/g, "β")
    .replace(/\\gamma/g, "γ")
    .replace(/\\theta/g, "θ")
    .replace(/\\lambda/g, "λ")
    .replace(/\\mu/g, "μ")
    .replace(/\\pi/g, "π")
    .replace(/\\sigma/g, "σ")
    .replace(/\\omega/g, "ω")
    .replace(/\\circ/g, "°")
    .replace(/\\degree/g, "°")
    .replace(/\\mol/g, "mol")
    .replace(/\^\{([^}]+)\}/g, (_, g: string) => toSuper(g))
    .replace(/\^([0-9+\-ni])/g, (_, g: string) => toSuper(g))
    .replace(/_\{([^}]+)\}/g, (_, g: string) => toSub(g))
    .replace(/_([0-9+\-])/g, (_, g: string) => toSub(g));
}

function getCalloutStyle(kind: string, colors: ThemeColors) {
  switch (kind) {
    case "DEFINITION":
    case "EXAMPLE":
      return {
        label: kind === "DEFINITION" ? "Definition" : "Worked Example",
        bg: colors.primarySoft,
        border: colors.primary,
        titleColor: colors.primaryDark,
      };
    case "FORMULA":
      return {
        label: "Formula",
        bg: colors.surfaceMuted,
        border: colors.primaryDark,
        titleColor: colors.primaryDark,
      };
    case "TIP":
    case "HINT":
      return {
        label: "Study Tip",
        bg: colors.successSoft,
        border: colors.success,
        titleColor: colors.success,
      };
    case "WARNING":
    case "WATCHOUT":
    case "CAUTION":
    case "IMPORTANT":
      return {
        label: kind === "IMPORTANT" ? "Important" : "Watch Out",
        bg: colors.warningSoft,
        border: colors.warning,
        titleColor: colors.warning,
      };
    case "SUMMARY":
    case "PRACTICE":
    case "PRACTICE_GROUP":
    case "STEP":
      return {
        label: kind === "SUMMARY" ? "Summary" : kind === "STEP" ? "Step" : "Practice",
        bg: colors.primarySoft,
        border: colors.primary,
        titleColor: colors.primaryDark,
      };
    case "NOTE":
    default:
      return {
        label: "Note",
        bg: colors.surfaceMuted,
        border: colors.borderStrong,
        titleColor: colors.textSecondary,
      };
  }
}
function renderInlineSpans(
  text: string,
  isUser: boolean,
  keyPrefix: string,
  styles: ReturnType<typeof createStyles>,
  depth = 0,
): React.ReactNode[] {
  const nested = (value: string, suffix: string) =>
    depth < 4
      ? renderInlineSpans(value, isUser, keyPrefix + "-" + suffix, styles, depth + 1)
      : value;
  const cleaned = text
    .replace(/\$\$([\s\S]*?)\$\$|\$([^$\n]+)\$/g, (_, b, i) => formatMathText(b ?? i ?? ""))
    .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, (_, inner: string) => formatChemBody(inner));

  return parseInlineMarkdown(cleaned).map((token, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (token.type === "link" && token.href) {
      return (
        <Text
          key={key}
          onPress={() => WebBrowser.openBrowserAsync(token.href!)}
          style={[styles.link, isUser && styles.linkUser]}
        >
          {nested(token.text, key)}
        </Text>
      );
    }
    if (token.type === "bold") {
      return (
        <Text key={key} style={styles.bold}>
          {nested(token.text, key)}
        </Text>
      );
    }
    if (token.type === "italic") {
      return (
        <Text key={key} style={styles.italic}>
          {nested(token.text, key)}
        </Text>
      );
    }
    if (token.type === "strike") {
      return (
        <Text key={key} style={styles.strikethrough}>
          {nested(token.text, key)}
        </Text>
      );
    }
    if (token.type === "code") {
      return (
        <Text key={key} style={[styles.inlineCode, isUser && styles.inlineCodeUser]}>
          {token.text}
        </Text>
      );
    }
    return <Text key={key}>{token.text}</Text>;
  });
}
// ── Syntax Highlighting (OneDark palette matching web MarkdownCode.tsx) ──────
const ONE_DARK = {
  bg: "#282c34",
  headerBg: "#21252b",
  border: "#3e4451",
  text: "#abb2bf",
  comment: "#7f848e",
  keyword: "#c678dd",
  string: "#98c379",
  number: "#d19a66",
  func: "#61afef",
  type: "#e5c07b",
  operator: "#56b6c2",
  lineNum: "#5c6370",
};

const KEYWORDS_RE = new Set([
  "def",
  "class",
  "import",
  "from",
  "as",
  "return",
  "if",
  "elif",
  "else",
  "for",
  "while",
  "in",
  "not",
  "and",
  "or",
  "try",
  "except",
  "finally",
  "with",
  "raise",
  "pass",
  "break",
  "continue",
  "lambda",
  "yield",
  "async",
  "await",
  "function",
  "const",
  "let",
  "var",
  "export",
  "default",
  "new",
  "this",
  "super",
  "extends",
  "implements",
  "interface",
  "type",
  "switch",
  "case",
  "throw",
  "catch",
  "SELECT",
  "FROM",
  "WHERE",
  "INSERT",
  "INTO",
  "VALUES",
  "UPDATE",
  "SET",
  "DELETE",
  "CREATE",
  "TABLE",
  "JOIN",
  "ON",
  "ORDER",
  "BY",
  "GROUP",
  "LIMIT",
  "select",
  "from",
  "where",
  "insert",
  "update",
  "delete",
  "create",
  "table",
  "join",
  "public",
  "private",
  "static",
  "void",
  "int",
  "float",
  "double",
  "boolean",
  "string",
  "number",
]);

const CONSTANTS_RE = new Set([
  "True",
  "False",
  "None",
  "true",
  "false",
  "null",
  "undefined",
  "NaN",
  "Infinity",
  "self",
]);

const TOKEN_REGEX =
  /(#.*$|\/\/.*$|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|\b\d+(?:\.\d+)?\b|\b[A-Za-z_][A-Za-z0-9_]*\b|[+\-*/=<>!&|^~%:;{}()[\].,]+)/gm;

function renderHighlightedLine(line: string, lineIdx: number): React.ReactNode {
  if (!line) return " ";
  const nodes: React.ReactNode[] = [];
  let lastIndex = 0;
  let tokIdx = 0;
  TOKEN_REGEX.lastIndex = 0;

  let match: RegExpExecArray | null;
  while ((match = TOKEN_REGEX.exec(line)) !== null) {
    if (match.index > lastIndex) {
      nodes.push(line.slice(lastIndex, match.index));
    }
    const token = match[0];
    let color = ONE_DARK.text;

    if (token.startsWith("#") || token.startsWith("//") || token.startsWith("/*")) {
      color = ONE_DARK.comment;
    } else if (token.startsWith('"') || token.startsWith("'") || token.startsWith("`")) {
      color = ONE_DARK.string;
    } else if (/^\d/.test(token)) {
      color = ONE_DARK.number;
    } else if (KEYWORDS_RE.has(token)) {
      color = ONE_DARK.keyword;
    } else if (CONSTANTS_RE.has(token)) {
      color = ONE_DARK.number;
    } else if (/^[A-Z][A-Za-z0-9_]*$/.test(token)) {
      color = ONE_DARK.type;
    } else if (/^[a-z_][A-Za-z0-9_]*$/.test(token)) {
      const nextChar = line[TOKEN_REGEX.lastIndex];
      color = nextChar === "(" ? ONE_DARK.func : ONE_DARK.text;
    } else if (/^[+\-*/=<>!&|^~%]+$/.test(token)) {
      color = ONE_DARK.operator;
    }

    nodes.push(
      <Text key={`${lineIdx}-${tokIdx++}`} style={{ color }}>
        {token}
      </Text>,
    );
    lastIndex = TOKEN_REGEX.lastIndex;
  }

  if (lastIndex < line.length) {
    nodes.push(line.slice(lastIndex));
  }
  return nodes;
}

function CodeBlockCard({
  lang,
  code,
  styles,
}: {
  lang: string;
  code: string;
  styles: ReturnType<typeof createStyles>;
}) {
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const [wrapLines, setWrapLines] = useState(false);
  const [showNumbers, setShowNumbers] = useState(false);

  const codeLines = useMemo(() => code.split("\n"), [code]);

  const handleCopy = async () => {
    await Clipboard.setStringAsync(code);
    setCopied(true);
    toast.success("Code copied.");
    setTimeout(() => setCopied(false), 1500);
  };

  const innerContent = (
    <View style={styles.codeBody}>
      {codeLines.map((ln, idx) => (
        <View key={idx} style={styles.codeLineRow}>
          {showNumbers ? <Text style={styles.codeLineNum}>{idx + 1}</Text> : null}
          <Text selectable style={[styles.codeText, wrapLines && styles.codeTextWrap]}>
            {renderHighlightedLine(ln, idx)}
          </Text>
        </View>
      ))}
    </View>
  );

  return (
    <View style={styles.codeBlock}>
      <View style={styles.codeHeader}>
        <Text style={styles.codeLang}>{lang || "code"}</Text>
        <View style={styles.codeActions}>
          <Pressable
            onPress={() => setWrapLines((w) => !w)}
            style={[styles.codeActionBtn, wrapLines && styles.codeActionBtnActive]}
          >
            <Text style={styles.codeActionText}>Wrap</Text>
          </Pressable>
          <Pressable
            onPress={() => setShowNumbers((n) => !n)}
            style={[styles.codeActionBtn, showNumbers && styles.codeActionBtnActive]}
          >
            <Text style={styles.codeActionText}>#</Text>
          </Pressable>
          <Pressable onPress={handleCopy} style={styles.codeCopyBtn}>
            <Ionicons
              name={copied ? "checkmark" : "copy-outline"}
              size={14}
              color={copied ? ONE_DARK.string : ONE_DARK.text}
            />
            <Text style={[styles.codeCopyText, copied && { color: ONE_DARK.string }]}>
              {copied ? "Copied" : "Copy"}
            </Text>
          </Pressable>
        </View>
      </View>
      {wrapLines ? (
        innerContent
      ) : (
        <ScrollView horizontal showsHorizontalScrollIndicator={false}>
          {innerContent}
        </ScrollView>
      )}
    </View>
  );
}

function InlineQuizBlock({ code, colors }: { code: string; colors: ThemeColors }) {
  const [selected, setSelected] = useState<Record<number, number>>({});
  const items = useMemo(() => {
    try {
      const parsed = JSON.parse(code) as
        | Array<{ question?: string; options?: string[]; answer?: number; explanation?: string }>
        | {
            questions?: Array<{
              question?: string;
              options?: string[];
              answer?: number;
              explanation?: string;
            }>;
          };
      return Array.isArray(parsed) ? parsed : (parsed.questions ?? []);
    } catch {
      return [];
    }
  }, [code]);

  if (items.length === 0) return null;

  return (
    <View
      style={{
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: 12,
        backgroundColor: colors.surface,
        padding: 12,
        marginVertical: 4,
        gap: 10,
      }}
    >
      <Text
        style={{
          fontSize: 12,
          fontWeight: "800",
          color: colors.primary,
          textTransform: "uppercase",
        }}
      >
        Practice Check
      </Text>
      {items.map((q, qIdx) => {
        const chosen = selected[qIdx];
        return (
          <View key={qIdx} style={{ gap: 6 }}>
            <RichMessageText content={`**${qIdx + 1}.** ${q.question || ""}`} />
            {(q.options || []).map((opt, oIdx) => {
              const isChosen = chosen === oIdx;
              const isCorrect = typeof q.answer === "number" && q.answer === oIdx;
              const showResult = chosen !== undefined;
              return (
                <Pressable
                  key={oIdx}
                  onPress={() => setSelected((prev) => ({ ...prev, [qIdx]: oIdx }))}
                  style={{
                    borderWidth: 1,
                    borderColor: showResult
                      ? isCorrect
                        ? colors.success
                        : isChosen
                          ? colors.danger
                          : colors.border
                      : isChosen
                        ? colors.primary
                        : colors.border,
                    backgroundColor: showResult && isCorrect ? colors.successSoft : colors.bg,
                    borderRadius: 10,
                    paddingHorizontal: 10,
                    paddingVertical: 8,
                  }}
                >
                  <RichMessageText content={opt} />
                </Pressable>
              );
            })}
            {chosen !== undefined && q.explanation ? (
              <View style={{ gap: 4 }}>
                <Text style={{ fontSize: 12, fontWeight: "700", color: colors.textSecondary }}>
                  Explanation
                </Text>
                <RichMessageText content={q.explanation} />
              </View>
            ) : null}
          </View>
        );
      })}
    </View>
  );
}

function InlineFlashcardsBlock({ code, colors }: { code: string; colors: ThemeColors }) {
  const [index, setIndex] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const cards = useMemo(() => {
    try {
      const parsed = JSON.parse(code) as
        | Array<{ front?: string; back?: string }>
        | { cards?: Array<{ front?: string; back?: string }> };
      return Array.isArray(parsed) ? parsed : (parsed.cards ?? []);
    } catch {
      return [];
    }
  }, [code]);

  if (cards.length === 0) return null;
  const current = cards[index % cards.length];

  return (
    <View
      style={{
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: 12,
        backgroundColor: colors.surface,
        padding: 12,
        marginVertical: 4,
        gap: 10,
      }}
    >
      <View style={{ flexDirection: "row", justifyContent: "space-between", alignItems: "center" }}>
        <Text
          style={{
            fontSize: 12,
            fontWeight: "800",
            color: colors.primary,
            textTransform: "uppercase",
          }}
        >
          Flashcard {(index % cards.length) + 1} / {cards.length}
        </Text>
        <Text style={{ fontSize: 11, color: colors.textMuted }}>
          {flipped ? "Answer" : "Tap card to flip"}
        </Text>
      </View>
      <Pressable
        onPress={() => setFlipped((f) => !f)}
        style={{
          minHeight: 90,
          justifyContent: "center",
          alignItems: "center",
          padding: 14,
          borderRadius: 10,
          backgroundColor: flipped ? colors.primarySoft : colors.surfaceMuted,
        }}
      >
        <RichMessageText content={flipped ? current.back || "" : current.front || ""} />
      </Pressable>
      {cards.length > 1 && (
        <View style={{ flexDirection: "row", justifyContent: "space-between" }}>
          <Pressable
            onPress={() => {
              setIndex((i) => (i - 1 + cards.length) % cards.length);
              setFlipped(false);
            }}
          >
            <Text style={{ fontSize: 13, fontWeight: "700", color: colors.primary }}>
              ← Previous
            </Text>
          </Pressable>
          <Pressable
            onPress={() => {
              setIndex((i) => (i + 1) % cards.length);
              setFlipped(false);
            }}
          >
            <Text style={{ fontSize: 13, fontWeight: "700", color: colors.primary }}>Next →</Text>
          </Pressable>
        </View>
      )}
    </View>
  );
}

export function RichMessageText({
  content,
  isUser = false,
  streaming = false,
}: RichMessageTextProps) {
  const { colors } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const normalized = useMemo<string>(() => {
    if (!content) return "";
    return prepareTutorMarkdown(content, streaming);
  }, [content, streaming]);

  if (!normalized) {
    return null;
  }

  const segments = normalized.split(/(```[\s\S]*?```)/g);

  return (
    <View style={styles.wrap}>
      {segments.map((seg, sIdx) => {
        if (seg.startsWith("```") && seg.endsWith("```")) {
          const rawInner = seg.slice(3, -3);
          const firstNewline = rawInner.indexOf("\n");
          const lang =
            firstNewline > -1 ? rawInner.slice(0, firstNewline).trim().toLowerCase() : "";
          const code = (firstNewline > -1 ? rawInner.slice(firstNewline + 1) : rawInner).trim();

          if (!streaming && lang === "quiz") {
            return <InlineQuizBlock key={`quiz-${sIdx}`} code={code} colors={colors} />;
          }
          if (!streaming && lang === "flashcards") {
            return <InlineFlashcardsBlock key={`fc-${sIdx}`} code={code} colors={colors} />;
          }
          if (!streaming && lang === "html-preview") {
            return <DiagramWebCard key={`html-${sIdx}`} kind="html" source={code} />;
          }
          if (!streaming && (lang === "mermaid" || MERMAID_PATTERN.test(code))) {
            return <DiagramWebCard key={`diag-${sIdx}`} kind="mermaid" source={code} />;
          }
          if (!streaming && ["smiles", "smi", "molecule", "chemistry:molecule"].includes(lang)) {
            return <DiagramWebCard key={`smiles-${sIdx}`} kind="smiles" source={code} />;
          }
          if (
            !streaming &&
            (["function-plot", "plot", "maths:graph"].includes(lang) ||
              (lang === "graph" && !MERMAID_PATTERN.test(code)) ||
              (/"fn"\s*:/.test(code) && /"xAxis"\s*:/.test(code)))
          ) {
            const cleanGraphCode = code.trim().startsWith("{")
              ? code
              : code.replace(/^[^{]*(\{[\s\S]*\})\s*$/, "$1");
            return <DiagramWebCard key={`graph-${sIdx}`} kind="graph" source={cleanGraphCode} />;
          }
          if (!streaming && ["geometry", "maths:geometry"].includes(lang)) {
            return (
              <EducationalDiagramCard key={`geometry-${sIdx}`} kind="geometry" source={code} />
            );
          }
          if (!streaming && ["fbd", "physics:fbd"].includes(lang)) {
            return <EducationalDiagramCard key={`fbd-${sIdx}`} kind="fbd" source={code} />;
          }
          if (!streaming && ["circuit", "physics:circuit"].includes(lang)) {
            return <EducationalDiagramCard key={`circuit-${sIdx}`} kind="circuit" source={code} />;
          }
          if (!streaming && (lang === "svg" || lang === "diagram" || code.startsWith("<svg"))) {
            return <DiagramWebCard key={`svg-${sIdx}`} kind="svg" source={code} />;
          }
          if (!streaming && (lang === "math" || lang === "latex" || lang === "tex")) {
            return <DiagramWebCard key={`math-${sIdx}`} kind="math" source={code} />;
          }
          return <CodeBlockCard key={`code-${sIdx}`} lang={lang} code={code} styles={styles} />;
        }

        const lines = seg.split("\n");
        const blocks: React.ReactNode[] = [];
        let i = 0;

        while (i < lines.length) {
          const line = lines[i];
          const trimmed = line.trim();
          const key = `l-${sIdx}-${i}`;

          if (!trimmed) {
            blocks.push(<View key={key} style={{ height: 5 }} />);
            i++;
            continue;
          }

          if (/^(?:[-*_])(?:\s*[-*_]){2,}$/.test(trimmed)) {
            blocks.push(<View key={key} style={styles.hr} />);
            i++;
            continue;
          }

          // Multi-line or single-line $$ ... $$ display math / chemistry block
          if (trimmed.startsWith("$$")) {
            let latex: string;
            if (trimmed.endsWith("$$") && trimmed.length > 4) {
              latex = trimmed.slice(2, -2).trim();
              i++;
            } else {
              const mathLines: string[] = [trimmed.slice(2)];
              i++;
              while (i < lines.length) {
                const cur = lines[i].trim();
                if (cur.endsWith("$$")) {
                  mathLines.push(cur.slice(0, -2));
                  i++;
                  break;
                }
                mathLines.push(lines[i]);
                i++;
              }
              latex = mathLines.join("\n").trim();
            }

            if (latex) {
              if (!streaming) {
                blocks.push(<DiagramWebCard key={key} kind="math" source={latex} />);
              } else {
                blocks.push(
                  <View key={key} style={styles.mathBlock}>
                    <Text selectable style={styles.mathBlockText}>
                      {formatMathText(latex)}
                    </Text>
                  </View>,
                );
              }
            }
            continue;
          }

          const tableHeader = parseMarkdownTableRow(line);
          const tableSeparator = i + 1 < lines.length ? parseMarkdownTableRow(lines[i + 1]) : null;
          if (tableHeader && isMarkdownTableSeparator(tableSeparator)) {
            const tableRows: string[][] = [tableHeader];
            i += 2;
            while (i < lines.length) {
              const row = parseMarkdownTableRow(lines[i]);
              if (!row || isMarkdownTableSeparator(row)) break;
              tableRows.push(row);
              i++;
            }
            blocks.push(
              <ScrollView
                key={key}
                horizontal
                showsHorizontalScrollIndicator={false}
                style={styles.tableScroll}
              >
                <View style={styles.tableWrap}>
                  {tableRows.map((row, rIdx) => (
                    <View
                      key={key + "-r-" + rIdx}
                      style={[styles.tableRow, rIdx === 0 && styles.tableHeaderRow]}
                    >
                      {row.map((cell, cIdx) => (
                        <Text
                          key={key + "-r-" + rIdx + "-c-" + cIdx}
                          selectable
                          style={[styles.tableCell, rIdx === 0 && styles.tableHeaderText]}
                        >
                          {renderInlineSpans(cell, false, key + "-" + rIdx + "-" + cIdx, styles)}
                        </Text>
                      ))}
                    </View>
                  ))}
                </View>
              </ScrollView>,
            );
            continue;
          }

          if (trimmed.startsWith(">")) {
            const quoteLines: string[] = [];
            while (i < lines.length && lines[i].trim().startsWith(">")) {
              quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
              i++;
            }
            const firstLine = quoteLines[0] || "";
            const calloutMatch = /^\[!([A-Za-z_]+)\]\s*(.*)$/.exec(firstLine);
            if (calloutMatch) {
              const kind = calloutMatch[1].toUpperCase();
              const styleDef = getCalloutStyle(kind, colors);
              const bodyLines = [
                ...(calloutMatch[2] ? [calloutMatch[2]] : []),
                ...quoteLines.slice(1),
              ];
              blocks.push(
                <View
                  key={key}
                  style={[
                    styles.calloutCard,
                    {
                      backgroundColor: styleDef.bg,
                      borderLeftColor: styleDef.border,
                    },
                  ]}
                >
                  <Text style={[styles.calloutTitle, { color: styleDef.titleColor }]}>
                    {styleDef.label}
                  </Text>
                  {bodyLines.map((bl, bIdx) => (
                    <Text key={`${key}-cb-${bIdx}`} selectable style={styles.body}>
                      {renderInlineSpans(bl, false, `${key}-cb-${bIdx}`, styles)}
                    </Text>
                  ))}
                </View>,
              );
            } else {
              blocks.push(
                <View key={key} style={styles.quoteBox}>
                  <Text selectable style={[styles.body, isUser && styles.bodyUser]}>
                    {renderInlineSpans(quoteLines.join("\n"), isUser, key, styles)}
                  </Text>
                </View>,
              );
            }
            continue;
          }

          if (/^#{4,6}\s+/.test(trimmed)) {
            blocks.push(
              <Text key={key} selectable style={[styles.h4, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.replace(/^#{4,6}\s+/, ""), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }

          if (trimmed.startsWith("# ")) {
            blocks.push(
              <Text key={key} selectable style={[styles.h1, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(2), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }
          if (trimmed.startsWith("### ")) {
            blocks.push(
              <Text key={key} selectable style={[styles.h3, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(4), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }

          if (trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
            const offset = trimmed.startsWith("## ") ? 3 : 2;
            blocks.push(
              <Text key={key} selectable style={[styles.h2, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(offset), isUser, key, styles)}
              </Text>,
            );
            i++;
            continue;
          }

          const listItem = parseListItem(line);
          if (listItem) {
            blocks.push(
              <View
                key={key}
                style={[styles.bulletRow, { marginLeft: Math.min(listItem.indent, 12) * 4 }]}
              >
                <Text style={[styles.bulletDot, isUser && styles.bodyUser]}>
                  {listItem.kind === "task"
                    ? listItem.checked
                      ? "☑"
                      : "☐"
                    : listItem.kind === "ordered"
                      ? listItem.marker
                      : "•"}
                </Text>
                <Text selectable style={[styles.body, styles.flex1, isUser && styles.bodyUser]}>
                  {renderInlineSpans(listItem.content, isUser, key, styles)}
                </Text>
              </View>,
            );
            i++;
            continue;
          }
          // Match CommonMark paragraph behaviour: source line wraps inside a
          // paragraph should not become separate text blocks on mobile.
          const paragraphLines = [trimmed];
          i++;
          while (i < lines.length) {
            const next = lines[i].trim();
            if (
              !next ||
              /^(?:#{1,6}\\s|>|\\$\\$|[-*+]\\s+|\\d+[.)]\\s+|(?:[-*_])(?:\\s*[-*_]){2,}$)/.test(next)
            ) {
              break;
            }
            const nextTableRow = parseMarkdownTableRow(lines[i]);
            const followingTableSeparator =
              i + 1 < lines.length ? parseMarkdownTableRow(lines[i + 1]) : null;
            if (nextTableRow && isMarkdownTableSeparator(followingTableSeparator)) break;
            paragraphLines.push(next);
            i++;
          }
          blocks.push(
            <Text key={key} selectable style={[styles.body, isUser && styles.bodyUser]}>
              {renderInlineSpans(paragraphLines.join(" "), isUser, key, styles)}
            </Text>,
          );
        }

        return blocks;
      })}
    </View>
  );
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { gap: 4, width: "100%", minWidth: 0, flexShrink: 1 },
    flex1: { flex: 1, minWidth: 0, flexShrink: 1 },
    // Mirrors the web tutor's 15px / 1.72 typography scale.
    body: {
      fontSize: 15,
      lineHeight: 25.8,
      color: colors.text,
      flexShrink: 1,
      marginBottom: 8,
    },
    bodyUser: { color: colors.white },
    bold: { fontWeight: "700" },
    italic: { fontStyle: "italic" },
    strikethrough: { textDecorationLine: "line-through" },
    link: {
      color: colors.primary,
      textDecorationLine: "underline",
      fontWeight: "600",
    },
    linkUser: { color: colors.white },
    h1: { fontSize: 22, fontWeight: "800", color: colors.text, marginTop: 8 },
    h2: { fontSize: 19, fontWeight: "800", color: colors.text, marginTop: 6 },
    h3: { fontSize: 17, fontWeight: "700", color: colors.text, marginTop: 4 },
    h4: { fontSize: 15, fontWeight: "700", color: colors.text, marginTop: 3 },
    hr: { height: 1, backgroundColor: colors.border, marginVertical: 8 },
    inlineCode: {
      fontFamily: "monospace",
      backgroundColor: colors.surfaceMuted,
      color: colors.primaryDark,
      fontSize: 14.5,
    },
    inlineCodeUser: {
      backgroundColor: "rgba(255,255,255,0.2)",
      color: colors.white,
    },
    codeBlock: {
      backgroundColor: ONE_DARK.bg,
      borderRadius: 10,
      borderWidth: 1,
      borderColor: ONE_DARK.border,
      overflow: "hidden",
      marginVertical: 4,
      width: "100%",
    },
    codeHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      backgroundColor: ONE_DARK.headerBg,
      borderBottomWidth: 1,
      borderBottomColor: ONE_DARK.border,
      paddingHorizontal: 12,
      paddingVertical: 7,
    },
    codeLang: {
      fontSize: 11,
      fontWeight: "700",
      color: ONE_DARK.type,
      textTransform: "uppercase",
    },
    codeActions: {
      flexDirection: "row",
      alignItems: "center",
      gap: 8,
    },
    codeActionBtn: {
      paddingHorizontal: 6,
      paddingVertical: 2,
      borderRadius: 5,
      borderWidth: 1,
      borderColor: ONE_DARK.border,
    },
    codeActionBtnActive: {
      backgroundColor: "rgba(97, 175, 239, 0.2)",
      borderColor: ONE_DARK.func,
    },
    codeActionText: {
      fontSize: 11,
      fontWeight: "600",
      color: ONE_DARK.text,
    },
    codeCopyBtn: { flexDirection: "row", alignItems: "center", gap: 4, paddingLeft: 2 },
    codeCopyText: {
      fontSize: 11,
      fontWeight: "700",
      color: ONE_DARK.text,
    },
    codeBody: {
      padding: 12,
      gap: 1,
    },
    codeLineRow: {
      flexDirection: "row",
      alignItems: "flex-start",
      gap: 10,
    },
    codeLineNum: {
      fontFamily: "monospace",
      fontSize: 12,
      lineHeight: 20,
      color: ONE_DARK.lineNum,
      minWidth: 22,
      textAlign: "right",
    },
    codeText: {
      fontFamily: "monospace",
      fontSize: 13.5,
      lineHeight: 20,
      color: ONE_DARK.text,
    },
    codeTextWrap: {
      flexShrink: 1,
      flex: 1,
    },
    mathBlock: {
      backgroundColor: colors.surfaceMuted,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      marginVertical: 4,
      alignItems: "center",
    },
    mathBlockText: {
      fontSize: 16,
      fontWeight: "600",
      color: colors.text,
      textAlign: "center",
    },
    calloutCard: {
      borderLeftWidth: 3,
      borderRadius: 10,
      paddingHorizontal: 12,
      paddingVertical: 10,
      marginVertical: 4,
      gap: 4,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    calloutTitle: {
      fontSize: 12,
      fontWeight: "800",
      textTransform: "uppercase",
      flexShrink: 1,
    },
    quoteBox: {
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      paddingLeft: 10,
      marginVertical: 3,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    bulletRow: {
      flexDirection: "row",
      gap: 8,
      paddingLeft: 4,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    bulletDot: {
      fontSize: 16,
      lineHeight: 24,
      fontWeight: "700",
      color: colors.primary,
    },
    tableScroll: { marginVertical: 4 },
    tableWrap: {
      borderWidth: 1,
      borderColor: colors.border,
      borderRadius: 8,
      overflow: "hidden",
    },
    tableRow: {
      flexDirection: "row",
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
    },
    tableHeaderRow: { backgroundColor: colors.surfaceMuted },
    tableCell: {
      // Keep columns readable and let the horizontal ScrollView handle overflow,
      // matching the web renderer's scrollable table wrapper.
      width: 150,
      minWidth: 150,
      maxWidth: 220,
      flexShrink: 0,
      paddingHorizontal: 12,
      paddingVertical: 9,
      fontSize: 13,
      lineHeight: 19,
      color: colors.text,
    },
    tableHeaderText: { fontWeight: "700", color: colors.text },
  });
