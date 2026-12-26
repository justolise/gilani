import React, { useMemo, useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import * as Clipboard from "expo-clipboard";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import {
  formatMathSymbols,
  isMarkdownCalloutType,
  MARKDOWN_CALLOUT_LABELS,
  MERMAID_DIAGRAM_PATTERN,
  needsRichKatexRendering,
  parseInlineMarkdown,
  parseMarkdownDocument,
  parseSharedQuizBlock,
  parseSharedFlashcardsBlock,
  prepareMarkdownContent,
  replaceBareLatexSymbols,
  resolveMarkdownCodeBlock,
  resolveMarkdownFencedCallout,
  validateEducationalBlock,
  type MarkdownContentKind,
} from "@gilaniai/markdown-core";
import { useToast } from "../context/ToastContext";
import { ThemeColors } from "../theme/colors";
import { useTheme } from "../theme/ThemeContext";
import { DiagramWebCard } from "./DiagramWebCard";
import { EducationalDiagramCard } from "./EducationalDiagramCard";

interface RichMessageTextProps {
  content: string;
  isUser?: boolean;
  streaming?: boolean;
  contentKind?: MarkdownContentKind;
}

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
  const withChem = raw.replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, (_, inner: string) =>
    formatChemBody(inner),
  );
  return formatMathSymbols(withChem)
    .replace(
      /\\begin\{(?:aligned|alignedat|gathered|gather|equation\*?|split|cases|matrix|pmatrix|bmatrix)\}/g,
      "",
    )
    .replace(
      /\\end\{(?:aligned|alignedat|gathered|gather|equation\*?|split|cases|matrix|pmatrix|bmatrix)\}/g,
      "",
    )
    .replace(/\\left|\\right/g, "")
    .replace(/\\quad|\\qquad/g, "  ")
    .replace(/\\,|\\;/g, " ")
    .replace(/&/g, " ")
    .replace(/\\\\/g, "\n");
}

function getCalloutStyle(kind: string, colors: ThemeColors) {
  const label = MARKDOWN_CALLOUT_LABELS[kind] ?? "Note";
  switch (kind) {
    case "DEFINITION":
    case "EXAMPLE":
      return {
        label,
        bg: colors.primarySoft,
        border: colors.primary,
        titleColor: colors.primaryDark,
      };
    case "FORMULA":
      return {
        label,
        bg: colors.surfaceMuted,
        border: colors.primaryDark,
        titleColor: colors.primaryDark,
      };
    case "TIP":
    case "HINT":
      return {
        label,
        bg: colors.successSoft,
        border: colors.success,
        titleColor: colors.success,
      };
    case "WARNING":
    case "WATCHOUT":
    case "CAUTION":
    case "IMPORTANT":
      return {
        label,
        bg: colors.warningSoft,
        border: colors.warning,
        titleColor: colors.warning,
      };
    case "SUMMARY":
    case "PRACTICE":
    case "PRACTICE_GROUP":
    case "STEP":
      return {
        label,
        bg: colors.primarySoft,
        border: colors.primary,
        titleColor: colors.primaryDark,
      };
    case "NOTE":
    default:
      return {
        label,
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
  const cleaned = replaceBareLatexSymbols(
    text
      // Restore escaped Markdown/math delimiters before parsing inline tokens.
      .replace(/\\\*\\\*([\s\S]+?)\\\*\\\*/g, "**$1**")
      .replace(/\\\\\$/g, "$")
      .replace(/\\([*_~])/g, "$1")
      .replace(/\^°/g, "°")
      .replace(/\$\$([\s\S]*?)\$\$|\$([^$\n]+)\$/g, (_, b, i) => formatMathText(b ?? i ?? ""))
      .replace(/\\ce\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}/g, (_, inner: string) =>
        formatChemBody(inner),
      ),
  );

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
// ── Syntax Highlighting (OneDark / OneLight matching web MarkdownCode.tsx) ─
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

const ONE_LIGHT = {
  bg: "transparent",
  headerBg: "transparent",
  border: "#d5ccc0",
  text: "#2c241d",
  comment: "#8c7f72",
  keyword: "#9333ea",
  string: "#15803d",
  number: "#b45309",
  func: "#2563eb",
  type: "#b04203",
  operator: "#0f766e",
  lineNum: "#9c8f82",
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

function renderHighlightedLine(
  line: string,
  lineIdx: number,
  palette: typeof ONE_DARK,
): React.ReactNode {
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
    let color = palette.text;

    if (token.startsWith("#") || token.startsWith("//") || token.startsWith("/*")) {
      color = palette.comment;
    } else if (token.startsWith('"') || token.startsWith("'") || token.startsWith("`")) {
      color = palette.string;
    } else if (/^\d/.test(token)) {
      color = palette.number;
    } else if (KEYWORDS_RE.has(token)) {
      color = palette.keyword;
    } else if (CONSTANTS_RE.has(token)) {
      color = palette.number;
    } else if (/^[A-Z][A-Za-z0-9_]*$/.test(token)) {
      color = palette.type;
    } else if (/^[a-z_][A-Za-z0-9_]*$/.test(token)) {
      const nextChar = line[TOKEN_REGEX.lastIndex];
      color = nextChar === "(" ? palette.func : palette.text;
    } else if (/^[+\-*/=<>!&|^~%]+$/.test(token)) {
      color = palette.operator;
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
  isDark,
}: {
  lang: string;
  code: string;
  styles: ReturnType<typeof createStyles>;
  isDark: boolean;
}) {
  const palette = isDark ? ONE_DARK : ONE_LIGHT;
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
          {showNumbers ? (
            <Text style={[styles.codeLineNum, { color: palette.lineNum }]}>{idx + 1}</Text>
          ) : null}
          <Text
            selectable
            style={[styles.codeText, { color: palette.text }, wrapLines && styles.codeTextWrap]}
          >
            {renderHighlightedLine(ln, idx, palette)}
          </Text>
        </View>
      ))}
    </View>
  );

  return (
    <View style={styles.codeBlock}>
      <View style={styles.codeHeader}>
        <Text style={[styles.codeLang, { color: palette.type }]}>{lang || "code"}</Text>
        <View style={styles.codeActions}>
          <Pressable
            onPress={() => setWrapLines((w) => !w)}
            style={[
              styles.codeActionBtn,
              { borderColor: palette.border },
              wrapLines && {
                backgroundColor: isDark ? "rgba(97, 175, 239, 0.2)" : "rgba(37, 99, 235, 0.12)",
                borderColor: palette.func,
              },
            ]}
          >
            <Text style={[styles.codeActionText, { color: palette.text }]}>Wrap</Text>
          </Pressable>
          <Pressable
            onPress={() => setShowNumbers((n) => !n)}
            style={[
              styles.codeActionBtn,
              { borderColor: palette.border },
              showNumbers && {
                backgroundColor: isDark ? "rgba(97, 175, 239, 0.2)" : "rgba(37, 99, 235, 0.12)",
                borderColor: palette.func,
              },
            ]}
          >
            <Text style={[styles.codeActionText, { color: palette.text }]}>#</Text>
          </Pressable>
          <Pressable onPress={handleCopy} style={styles.codeCopyBtn}>
            <Ionicons
              name={copied ? "checkmark" : "copy-outline"}
              size={14}
              color={copied ? palette.string : palette.text}
            />
            <Text
              style={[
                styles.codeCopyText,
                { color: palette.text },
                copied && { color: palette.string },
              ]}
            >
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
  const items = useMemo(() => parseSharedQuizBlock(code)?.questions ?? [], [code]);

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
            <RichMessageText content={`**${qIdx + 1}.** ${q.question || ""}`} contentKind="quiz" />
            {(q.options || []).map((opt, oIdx) => {
              const isChosen = chosen === oIdx;
              const isCorrect = typeof q.answerIndex === "number" && q.answerIndex === oIdx;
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
                  <RichMessageText content={opt} contentKind="quiz" />
                </Pressable>
              );
            })}
            {chosen !== undefined && q.explanation ? (
              <View style={{ gap: 4 }}>
                <Text style={{ fontSize: 12, fontWeight: "700", color: colors.textSecondary }}>
                  Explanation
                </Text>
                <RichMessageText content={q.explanation} contentKind="quiz" />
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
  const cards = useMemo(() => parseSharedFlashcardsBlock(code)?.cards ?? [], [code]);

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

function splitPracticeBlocks(blocks: ReturnType<typeof parseMarkdownDocument>["blocks"]) {
  const hasDivider = blocks.some((b) => b.type === "thematicBreak");
  if (hasDivider) {
    const groups: Array<typeof blocks> = [[]];
    for (const block of blocks) {
      if (block.type === "thematicBreak") {
        groups.push([]);
      } else {
        groups[groups.length - 1].push(block);
      }
    }
    return groups.filter((g) => g.length > 0);
  }

  // Fallback when multiple questions appear inside one PRACTICE card without `---` dividers:
  // group each paragraph/list item with any immediately following answer/solution/math block.
  const answerRe =
    /^\s*(?:\*{0,2})(?:answer|solution|model\s+answer|marking\s+scheme|worked\s+solution|hint)(?:\*{0,2})\s*[:\-–]/i;
  const groups: Array<typeof blocks> = [];
  for (const block of blocks) {
    if (block.type === "list") {
      for (const item of block.items) {
        groups.push([{ type: "paragraph", lines: [item.text] }]);
      }
      continue;
    }
    const isAnswer =
      (block.type === "paragraph" && answerRe.test(block.lines[0] || "")) ||
      (block.type === "heading" && answerRe.test(block.text || ""));
    if ((isAnswer || block.type === "math") && groups.length > 0) {
      groups[groups.length - 1].push(block);
    } else {
      groups.push([block]);
    }
  }
  return groups.filter((g) => g.length > 0);
}

function splitPracticeAnswerBlocks(blocks: ReturnType<typeof parseMarkdownDocument>["blocks"]) {
  const answerRe =
    /^\s*(?:\*{0,2})(?:answer|solution|model\s+answer|marking\s+scheme|worked\s+solution)(?:\*{0,2})\s*[:\-–]/i;
  const splitIdx = blocks.findIndex((b) => {
    if (b.type === "paragraph") return answerRe.test(b.lines[0] || "");
    if (b.type === "heading") return answerRe.test(b.text || "");
    return false;
  });
  if (splitIdx === -1) {
    return { questionBlocks: blocks, answerBlocks: [] as typeof blocks };
  }
  return {
    questionBlocks: blocks.slice(0, splitIdx),
    answerBlocks: blocks.slice(splitIdx),
  };
}

function PracticeQuestionItem({
  index,
  blocks,
  renderBlocksFn,
  keyPrefix,
  colors,
  styles,
}: {
  index: number;
  blocks: ReturnType<typeof parseMarkdownDocument>["blocks"];
  renderBlocksFn: (
    blocks: ReturnType<typeof parseMarkdownDocument>["blocks"],
    prefix: string,
    nestUser?: boolean,
  ) => React.ReactNode;
  keyPrefix: string;
  colors: ThemeColors;
  styles: ReturnType<typeof createStyles>;
}) {
  const [showSolution, setShowSolution] = useState(false);
  const { questionBlocks, answerBlocks } = splitPracticeAnswerBlocks(blocks);

  return (
    <View style={styles.practiceItem}>
      <View style={styles.practiceRow}>
        <View style={styles.practiceBadge}>
          <Text style={styles.practiceBadgeText}>{index}</Text>
        </View>
        <View style={styles.flex1}>{renderBlocksFn(questionBlocks, `${keyPrefix}-q`, false)}</View>
      </View>
      {answerBlocks.length > 0 ? (
        <View style={styles.practiceSolutionWrap}>
          <Pressable
            onPress={() => setShowSolution((v) => !v)}
            style={styles.practiceSolutionBtn}
            accessibilityRole="button"
          >
            <Ionicons
              name={showSolution ? "eye-off-outline" : "eye-outline"}
              size={14}
              color={colors.text}
            />
            <Text style={styles.practiceSolutionBtnText}>
              {showSolution ? "Hide Solution" : "Show Solution"}
            </Text>
          </Pressable>
          {showSolution ? (
            <View style={styles.practiceSolutionBox}>
              <View style={styles.practiceSolutionTitleRow}>
                <Ionicons name="checkmark-circle-outline" size={14} color={colors.success} />
                <Text style={[styles.practiceSolutionTitle, { color: colors.success }]}>
                  Solution
                </Text>
              </View>
              {renderBlocksFn(answerBlocks, `${keyPrefix}-a`, false)}
            </View>
          ) : null}
        </View>
      ) : null}
    </View>
  );
}

export function RichMessageText({
  content,
  isUser = false,
  streaming = false,
  contentKind = "tutor",
}: RichMessageTextProps) {
  const { colors, isDark } = useTheme();
  const styles = useMemo(() => createStyles(colors), [colors]);

  const normalized = useMemo<string>(() => {
    if (!content) return "";
    return prepareMarkdownContent(content, { streaming, kind: contentKind });
  }, [content, streaming, contentKind]);

  const document = useMemo(() => parseMarkdownDocument(normalized), [normalized]);

  if (!normalized) {
    return null;
  }

  const renderBlocks = (
    blocks: ReturnType<typeof parseMarkdownDocument>["blocks"],
    prefix: string,
    nestUser = isUser,
  ): React.ReactNode =>
    blocks.map((block, index) => {
      const key = `${prefix}-${index}`;

      if (block.type === "thematicBreak") {
        return <View key={key} style={styles.hr} />;
      }

      if (block.type === "heading") {
        const headingStyle =
          block.depth === 1
            ? styles.h1
            : block.depth === 2
              ? styles.h2
              : block.depth === 3
                ? styles.h3
                : styles.h4;

        return (
          <Text key={key} selectable style={[headingStyle, nestUser && styles.bodyUser]}>
            {renderInlineSpans(block.text, nestUser, key, styles)}
          </Text>
        );
      }

      if (block.type === "paragraph") {
        const text = block.lines.join(" ");
        // Handle bare `[!WARNING] ...` / `[!TIP] ...` callouts emitted without a leading `> `.
        const bareCallout = /^\[!([A-Za-z_]+)\]\s+([\s\S]+)$/.exec(text.trim());
        if (bareCallout && isMarkdownCalloutType(bareCallout[1])) {
          const kind = bareCallout[1].toUpperCase();
          const styleDef = getCalloutStyle(kind, colors);
          const innerDoc = parseMarkdownDocument(bareCallout[2]);
          return (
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
              {renderBlocks(innerDoc.blocks, `${key}-bc`, false)}
            </View>
          );
        }
        if (!streaming && !nestUser && needsRichKatexRendering(text)) {
          return (
            <DiagramWebCard
              key={key}
              kind="inline-math"
              source={text}
              fallbackText={formatMathText(text)}
              fallbackNode={
                <Text selectable style={styles.body}>
                  {renderInlineSpans(text, false, key, styles)}
                </Text>
              }
            />
          );
        }
        return (
          <Text key={key} selectable style={[styles.body, nestUser && styles.bodyUser]}>
            {renderInlineSpans(text, nestUser, key, styles)}
          </Text>
        );
      }

      if (block.type === "table") {
        return (
          <ScrollView
            key={key}
            horizontal
            showsHorizontalScrollIndicator={false}
            style={styles.tableScroll}
          >
            <View style={styles.tableWrap}>
              {block.rows.map((row, rowIndex) => (
                <View
                  key={`${key}-r-${rowIndex}`}
                  style={[styles.tableRow, rowIndex === 0 && styles.tableHeaderRow]}
                >
                  {row.map((cell, cellIndex) => (
                    <Text
                      key={`${key}-r-${rowIndex}-c-${cellIndex}`}
                      selectable
                      style={[styles.tableCell, rowIndex === 0 && styles.tableHeaderText]}
                    >
                      {renderInlineSpans(cell, false, `${key}-${rowIndex}-${cellIndex}`, styles)}
                    </Text>
                  ))}
                </View>
              ))}
            </View>
          </ScrollView>
        );
      }

      if (block.type === "blockquote") {
        const firstLine = block.lines[0] || "";
        const calloutMatch = /^\[!([A-Za-z_]+)\]\s*(.*)$/.exec(firstLine);

        if (calloutMatch && isMarkdownCalloutType(calloutMatch[1])) {
          const kind = calloutMatch[1].toUpperCase();
          const styleDef = getCalloutStyle(kind, colors);
          const bodyLines = [
            ...(calloutMatch[2] ? [calloutMatch[2]] : []),
            ...block.lines.slice(1),
          ];
          const innerDoc = parseMarkdownDocument(bodyLines.join("\n"));

          if (kind === "PRACTICE_GROUP" || kind === "PRACTICE") {
            const groups = splitPracticeBlocks(innerDoc.blocks);
            if (groups.length === 0) return null;
            return (
              <View
                key={key}
                style={[
                  styles.calloutCard,
                  styles.practiceCard,
                  {
                    backgroundColor: styleDef.bg,
                    borderLeftColor: styleDef.border,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.calloutTitle,
                    styles.practiceCardTitle,
                    { color: styleDef.titleColor },
                  ]}
                >
                  {styleDef.label}
                </Text>
                <View style={styles.practiceList}>
                  {groups.map((groupBlocks, qIdx) => (
                    <PracticeQuestionItem
                      key={`${key}-p-${qIdx}`}
                      index={qIdx + 1}
                      blocks={groupBlocks}
                      renderBlocksFn={renderBlocks}
                      keyPrefix={`${key}-p-${qIdx}`}
                      colors={colors}
                      styles={styles}
                    />
                  ))}
                </View>
              </View>
            );
          }

          return (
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
              {renderBlocks(innerDoc.blocks, `${key}-cb`, false)}
            </View>
          );
        }

        const innerQuoteBlocks =
          block.blocks.length > 0
            ? block.blocks
            : parseMarkdownDocument(block.lines.join("\n")).blocks;
        return (
          <View key={key} style={styles.quoteBox}>
            {renderBlocks(innerQuoteBlocks, `${key}-q`, nestUser)}
          </View>
        );
      }

      if (block.type === "list") {
        const visibleItems = block.items.filter((item) => item.text.trim().length > 0);
        if (visibleItems.length === 0) return null;
        return (
          <View key={key}>
            {visibleItems.map((item, itemIndex) => (
              <View
                key={`${key}-item-${itemIndex}`}
                style={[styles.bulletRow, { marginLeft: Math.min(item.indent, 12) * 4 }]}
              >
                <Text style={[styles.bulletDot, nestUser && styles.bodyUser]}>
                  {item.task
                    ? item.checked
                      ? "☑"
                      : "☐"
                    : /^\d/.test(item.marker)
                      ? item.marker
                      : "•"}
                </Text>
                {!streaming && !nestUser && needsRichKatexRendering(item.text) ? (
                  <View style={styles.flex1}>
                    <DiagramWebCard
                      kind="inline-math"
                      source={item.text}
                      fallbackText={formatMathText(item.text)}
                      fallbackNode={
                        <Text selectable style={styles.body}>
                          {renderInlineSpans(item.text, false, `${key}-item-${itemIndex}`, styles)}
                        </Text>
                      }
                    />
                  </View>
                ) : (
                  <Text selectable style={[styles.body, styles.flex1, nestUser && styles.bodyUser]}>
                    {renderInlineSpans(item.text, nestUser, `${key}-item-${itemIndex}`, styles)}
                  </Text>
                )}
              </View>
            ))}
          </View>
        );
      }

      if (block.type === "math") {
        return streaming ? (
          <View key={key} style={styles.mathBlock}>
            <Text selectable style={styles.mathBlockText}>
              {formatMathText(block.value)}
            </Text>
          </View>
        ) : (
          <DiagramWebCard
            key={key}
            kind="math"
            source={block.value}
            fallbackText={formatMathText(block.value)}
          />
        );
      }

      if (block.type === "code") {
        const lang = block.language;
        const code = block.value.trim();
        const blockKind = resolveMarkdownCodeBlock(lang);
        const fencedCallout = resolveMarkdownFencedCallout(lang);

        if (!streaming && fencedCallout) {
          const styleDef = getCalloutStyle(fencedCallout, colors);
          const innerCodeDoc = parseMarkdownDocument(code);

          if (fencedCallout === "PRACTICE") {
            const groups = splitPracticeBlocks(innerCodeDoc.blocks);
            if (groups.length === 0) return null;
            return (
              <View
                key={key}
                style={[
                  styles.calloutCard,
                  styles.practiceCard,
                  {
                    backgroundColor: styleDef.bg,
                    borderLeftColor: styleDef.border,
                  },
                ]}
              >
                <Text
                  style={[
                    styles.calloutTitle,
                    styles.practiceCardTitle,
                    { color: styleDef.titleColor },
                  ]}
                >
                  {styleDef.label}
                </Text>
                <View style={styles.practiceList}>
                  {groups.map((groupBlocks, qIdx) => (
                    <PracticeQuestionItem
                      key={`${key}-fcp-${qIdx}`}
                      index={qIdx + 1}
                      blocks={groupBlocks}
                      renderBlocksFn={renderBlocks}
                      keyPrefix={`${key}-fcp-${qIdx}`}
                      colors={colors}
                      styles={styles}
                    />
                  ))}
                </View>
              </View>
            );
          }

          return (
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
              {renderBlocks(innerCodeDoc.blocks, `${key}-fc`, false)}
            </View>
          );
        }

        if (!streaming && blockKind !== "code" && blockKind !== "math") {
          const validation = validateEducationalBlock(lang, code);
          if (!validation.valid) {
            return (
              <View key={key} style={styles.quoteBox}>
                <Text style={styles.body}>{validation.reason}</Text>
              </View>
            );
          }
        }

        if (!streaming && blockKind === "quiz") {
          return <InlineQuizBlock key={key} code={code} colors={colors} />;
        }

        if (!streaming && blockKind === "flashcards") {
          return <InlineFlashcardsBlock key={key} code={code} colors={colors} />;
        }

        if (!streaming && blockKind === "html-preview") {
          return <DiagramWebCard key={key} kind="html" source={code} />;
        }

        if (!streaming && (blockKind === "mermaid" || MERMAID_DIAGRAM_PATTERN.test(code))) {
          return <DiagramWebCard key={key} kind="mermaid" source={code} />;
        }

        if (!streaming && blockKind === "smiles") {
          return <DiagramWebCard key={key} kind="smiles" source={code} />;
        }

        if (
          !streaming &&
          (blockKind === "graph" ||
            (lang === "graph" && !MERMAID_DIAGRAM_PATTERN.test(code)) ||
            (/"fn"\s*:/.test(code) && /"xAxis"\s*:/.test(code)))
        ) {
          const cleanGraphCode = code.trim().startsWith("{")
            ? code
            : code.replace(/^[^{]*(\{[\s\S]*\})\s*$/, "$1");

          return <DiagramWebCard key={key} kind="graph" source={cleanGraphCode} />;
        }

        if (!streaming && blockKind === "geometry") {
          return <EducationalDiagramCard key={key} kind="geometry" source={code} />;
        }

        if (!streaming && blockKind === "fbd") {
          return <EducationalDiagramCard key={key} kind="fbd" source={code} />;
        }

        if (!streaming && blockKind === "circuit") {
          return <EducationalDiagramCard key={key} kind="circuit" source={code} />;
        }

        if (!streaming && (blockKind === "svg" || code.startsWith("<svg"))) {
          return <DiagramWebCard key={key} kind="svg" source={code} />;
        }

        if (!streaming && blockKind === "math") {
          return <DiagramWebCard key={key} kind="math" source={code} />;
        }

        return (
          <CodeBlockCard key={key} lang={lang} code={block.value} styles={styles} isDark={isDark} />
        );
      }

      return null;
    });

  return <View style={styles.wrap}>{renderBlocks(document.blocks, "markdown")}</View>;
}

const createStyles = (colors: ThemeColors) =>
  StyleSheet.create({
    wrap: { gap: 4, width: "100%", minWidth: 0, flexShrink: 1, paddingRight: 2 },
    flex1: { flex: 1, minWidth: 0, flexShrink: 1 },
    // Mirrors the web tutor's 15px / 1.72 typography scale with Android right-edge safety.
    body: {
      fontSize: 15,
      lineHeight: 25.8,
      color: colors.text,
      flexShrink: 1,
      minWidth: 0,
      paddingRight: 2,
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
    h1: {
      fontSize: 22,
      fontWeight: "800",
      color: colors.text,
      marginTop: 8,
      flexShrink: 1,
      paddingRight: 2,
    },
    h2: {
      fontSize: 19,
      fontWeight: "800",
      color: colors.text,
      marginTop: 6,
      flexShrink: 1,
      paddingRight: 2,
    },
    h3: {
      fontSize: 17,
      fontWeight: "700",
      color: colors.text,
      marginTop: 4,
      flexShrink: 1,
      paddingRight: 2,
    },
    h4: {
      fontSize: 15,
      fontWeight: "700",
      color: colors.text,
      marginTop: 3,
      flexShrink: 1,
      paddingRight: 2,
    },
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
      backgroundColor: "transparent",
      borderRadius: 10,
      borderWidth: 1,
      borderColor: colors.border,
      overflow: "hidden",
      marginVertical: 4,
      width: "100%",
    },
    codeHeader: {
      flexDirection: "row",
      justifyContent: "space-between",
      alignItems: "center",
      backgroundColor: "transparent",
      borderBottomWidth: 1,
      borderBottomColor: colors.border,
      paddingHorizontal: 12,
      paddingVertical: 7,
    },
    codeLang: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.text,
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
      borderColor: colors.borderStrong,
    },
    codeActionText: {
      fontSize: 11,
      fontWeight: "600",
      color: colors.text,
    },
    codeCopyBtn: { flexDirection: "row", alignItems: "center", gap: 4, paddingLeft: 2 },
    codeCopyText: {
      fontSize: 11,
      fontWeight: "700",
      color: colors.text,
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
      color: colors.textMuted,
      minWidth: 22,
      textAlign: "right",
    },
    codeText: {
      fontFamily: "monospace",
      fontSize: 13.5,
      lineHeight: 20,
      color: colors.text,
    },
    codeTextWrap: {
      flexShrink: 1,
      flex: 1,
    },
    mathBlock: {
      backgroundColor: "transparent",
      paddingHorizontal: 0,
      paddingVertical: 6,
      marginVertical: 2,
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
      overflow: "hidden",
    },
    calloutTitle: {
      fontSize: 12,
      fontWeight: "800",
      textTransform: "uppercase",
      flexShrink: 1,
    },
    practiceCard: {
      gap: 10,
    },
    practiceCardTitle: {
      paddingBottom: 6,
      borderBottomWidth: StyleSheet.hairlineWidth,
      borderBottomColor: colors.borderStrong,
    },
    practiceList: {
      gap: 12,
      width: "100%",
      minWidth: 0,
    },
    practiceItem: {
      gap: 6,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    practiceRow: {
      flexDirection: "row",
      alignItems: "flex-start",
      gap: 10,
      width: "100%",
      minWidth: 0,
    },
    practiceBadge: {
      width: 22,
      height: 22,
      borderRadius: 11,
      backgroundColor: colors.primary,
      alignItems: "center",
      justifyContent: "center",
      marginTop: 2,
      flexShrink: 0,
    },
    practiceBadgeText: {
      fontSize: 11,
      fontWeight: "800",
      color: colors.white,
    },
    practiceSolutionWrap: {
      paddingLeft: 32,
      gap: 6,
    },
    practiceSolutionBtn: {
      flexDirection: "row",
      alignItems: "center",
      alignSelf: "flex-start",
      gap: 6,
      borderWidth: 1,
      borderColor: colors.borderStrong,
      backgroundColor: colors.surface,
      borderRadius: 8,
      paddingHorizontal: 10,
      paddingVertical: 5,
    },
    practiceSolutionBtnText: {
      fontSize: 12,
      fontWeight: "600",
      color: colors.text,
    },
    practiceSolutionBox: {
      borderWidth: 1,
      borderColor: colors.success,
      backgroundColor: colors.successSoft,
      borderRadius: 8,
      padding: 10,
      gap: 4,
    },
    practiceSolutionTitleRow: {
      flexDirection: "row",
      alignItems: "center",
      gap: 5,
    },
    practiceSolutionTitle: {
      fontSize: 12,
      fontWeight: "700",
    },
    quoteBox: {
      borderLeftWidth: 3,
      borderLeftColor: colors.primary,
      paddingLeft: 10,
      paddingRight: 4,
      marginVertical: 3,
      width: "100%",
      minWidth: 0,
      flexShrink: 1,
    },
    bulletRow: {
      flexDirection: "row",
      gap: 8,
      paddingLeft: 4,
      paddingRight: 4,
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
      width: 120,
      minWidth: 110,
      maxWidth: 185,
      flexShrink: 0,
      paddingHorizontal: 10,
      paddingVertical: 8,
      fontSize: 13,
      lineHeight: 19,
      color: colors.text,
    },
    tableHeaderText: { fontWeight: "700", color: colors.text },
  });
