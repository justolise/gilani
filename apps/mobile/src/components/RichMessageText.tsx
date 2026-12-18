import React, { useState } from "react";
import { Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import * as Clipboard from "expo-clipboard";
import * as WebBrowser from "expo-web-browser";
import { Ionicons } from "@expo/vector-icons";
import { COLORS } from "../theme/colors";
import { DiagramWebCard } from "./DiagramWebCard";

interface RichMessageTextProps {
  content: string;
  isUser?: boolean;
  streaming?: boolean;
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

function formatMathText(raw: string): string {
  return raw
    .replace(/\\ce\{([^}]+)\}/g, "$1")
    .replace(/\\text\{([^}]+)\}/g, "$1")
    .replace(/\\textbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathbf\{([^}]+)\}/g, "$1")
    .replace(/\\mathrm\{([^}]+)\}/g, "$1")
    .replace(/\\frac\{([^}]+)\}\{([^}]+)\}/g, "($1)/($2)")
    .replace(/\\sqrt\{([^}]+)\}/g, "√($1)")
    .replace(/\\sum/g, "∑")
    .replace(/\\int/g, "∫")
    .replace(/\\infty/g, "∞")
    .replace(/\\rightarrow|\\to/g, "→")
    .replace(/\\leftarrow/g, "←")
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
    .replace(/\^\{([^}]+)\}/g, (_, g) => toSuper(g))
    .replace(/\^([0-9+\-ni])/g, (_, g) => toSuper(g))
    .replace(/_\{([^}]+)\}/g, (_, g) => toSub(g))
    .replace(/_([0-9+\-])/g, (_, g) => toSub(g));
}

function autoHealStreamingMarkdown(raw: string): string {
  const fenceCount = (raw.match(/```/g) || []).length;
  if (fenceCount % 2 === 1) {
    return `${raw}\n\`\`\``;
  }
  return raw;
}

const CALLOUT_STYLES: Record<
  string,
  { label: string; bg: string; border: string; titleColor: string }
> = {
  DEFINITION: {
    label: "Definition",
    bg: COLORS.primarySoft,
    border: COLORS.primary,
    titleColor: COLORS.primaryDark,
  },
  FORMULA: {
    label: "Formula",
    bg: "#f5f2ed",
    border: "#8c3402",
    titleColor: "#8c3402",
  },
  TIP: {
    label: "Study Tip",
    bg: COLORS.successSoft,
    border: COLORS.success,
    titleColor: COLORS.success,
  },
  EXAMPLE: {
    label: "Worked Example",
    bg: COLORS.primarySoft,
    border: COLORS.primary,
    titleColor: COLORS.primaryDark,
  },
  WARNING: {
    label: "Watch Out",
    bg: COLORS.warningSoft,
    border: COLORS.warning,
    titleColor: COLORS.warning,
  },
  WATCHOUT: {
    label: "Watch Out",
    bg: COLORS.warningSoft,
    border: COLORS.warning,
    titleColor: COLORS.warning,
  },
  NOTE: {
    label: "Note",
    bg: COLORS.surfaceMuted,
    border: COLORS.borderStrong,
    titleColor: COLORS.textSecondary,
  },
};

function renderInlineSpans(text: string, isUser: boolean, keyPrefix: string): React.ReactNode[] {
  const cleaned = text.replace(/\$\$([\s\S]*?)\$\$|\$([^$]+)\$/g, (_, b, i) =>
    formatMathText(b ?? i ?? ""),
  );
  const parts = cleaned.split(/(\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g);
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    const linkMatch = /^\[([^\]]+)\]\((https?:\/\/[^)]+)\)$/.exec(part);
    if (linkMatch) {
      return (
        <Text
          key={key}
          onPress={() => WebBrowser.openBrowserAsync(linkMatch[2])}
          style={[styles.link, isUser && styles.linkUser]}
        >
          {linkMatch[1]}
        </Text>
      );
    }
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <Text key={key} style={styles.bold}>
          {part.slice(2, -2)}
        </Text>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <Text key={key} style={[styles.inlineCode, isUser && styles.inlineCodeUser]}>
          {part.slice(1, -1)}
        </Text>
      );
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return (
        <Text key={key} style={styles.italic}>
          {part.slice(1, -1)}
        </Text>
      );
    }
    return <Text key={key}>{part}</Text>;
  });
}

function CodeBlockCard({ lang, code }: { lang: string; code: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    await Clipboard.setStringAsync(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <View style={styles.codeBlock}>
      <View style={styles.codeHeader}>
        <Text style={styles.codeLang}>{lang || "code"}</Text>
        <Pressable onPress={handleCopy} style={styles.codeCopyBtn}>
          <Ionicons name={copied ? "checkmark" : "copy-outline"} size={13} color="#fde6d8" />
          <Text style={styles.codeCopyText}>{copied ? "Copied" : "Copy"}</Text>
        </Pressable>
      </View>
      <ScrollView horizontal showsHorizontalScrollIndicator={false}>
        <Text selectable style={styles.codeText}>
          {code}
        </Text>
      </ScrollView>
    </View>
  );
}

export function RichMessageText({
  content,
  isUser = false,
  streaming = false,
}: RichMessageTextProps) {
  if (!content) {
    return <Text style={[styles.body, isUser && styles.bodyUser]}>…</Text>;
  }

  const normalized = streaming ? autoHealStreamingMarkdown(content) : content;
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
          if (!streaming && (lang === "mermaid" || lang === "svg" || code.startsWith("<svg"))) {
            return (
              <DiagramWebCard
                key={`diag-${sIdx}`}
                kind={lang === "mermaid" ? "mermaid" : "svg"}
                source={code}
              />
            );
          }
          return <CodeBlockCard key={`code-${sIdx}`} lang={lang} code={code} />;
        }

        const lines = seg.split("\n");
        const blocks: React.ReactNode[] = [];
        let i = 0;

        while (i < lines.length) {
          const line = lines[i];
          const trimmed = line.trim();
          const key = `l-${sIdx}-${i}`;

          if (!trimmed) {
            blocks.push(<View key={key} style={{ height: 4 }} />);
            i++;
            continue;
          }

          if (/^---+$/.test(trimmed)) {
            blocks.push(<View key={key} style={styles.hr} />);
            i++;
            continue;
          }

          // Block math $$...$$
          if (trimmed.startsWith("$$") && trimmed.endsWith("$$") && trimmed.length > 4) {
            const latex = trimmed.slice(2, -2).trim();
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
            i++;
            continue;
          }

          // Markdown table grouping
          if (/^\|.*\|$/.test(trimmed)) {
            const tableRows: string[][] = [];
            while (i < lines.length && /^\|.*\|$/.test(lines[i].trim())) {
              const rowStr = lines[i].trim();
              const cells = rowStr
                .split("|")
                .slice(1, -1)
                .map((c) => c.trim());
              const isSeparator = cells.length > 0 && cells.every((c) => /^[\s:-]+$/.test(c));
              if (!isSeparator) {
                tableRows.push(cells);
              }
              i++;
            }
            if (tableRows.length > 0) {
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
                        key={`${key}-r-${rIdx}`}
                        style={[styles.tableRow, rIdx === 0 && styles.tableHeaderRow]}
                      >
                        {row.map((cell, cIdx) => (
                          <Text
                            key={`${key}-r-${rIdx}-c-${cIdx}`}
                            selectable
                            style={[styles.tableCell, rIdx === 0 && styles.tableHeaderText]}
                          >
                            {renderInlineSpans(cell, false, `${key}-${rIdx}-${cIdx}`)}
                          </Text>
                        ))}
                      </View>
                    ))}
                  </View>
                </ScrollView>,
              );
            }
            continue;
          }

          // Callout / blockquote grouping
          if (trimmed.startsWith(">")) {
            const quoteLines: string[] = [];
            while (i < lines.length && lines[i].trim().startsWith(">")) {
              quoteLines.push(lines[i].trim().replace(/^>\s?/, ""));
              i++;
            }
            const firstLine = quoteLines[0] || "";
            const calloutMatch = /^\[!([A-Za-z]+)\]\s*(.*)$/.exec(firstLine);
            if (calloutMatch) {
              const kind = calloutMatch[1].toUpperCase();
              const styleDef = CALLOUT_STYLES[kind] || CALLOUT_STYLES.NOTE;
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
                      {renderInlineSpans(bl, false, `${key}-cb-${bIdx}`)}
                    </Text>
                  ))}
                </View>,
              );
            } else {
              blocks.push(
                <View key={key} style={styles.quoteBox}>
                  <Text selectable style={[styles.body, isUser && styles.bodyUser]}>
                    {renderInlineSpans(quoteLines.join("\n"), isUser, key)}
                  </Text>
                </View>,
              );
            }
            continue;
          }

          if (trimmed.startsWith("### ")) {
            blocks.push(
              <Text key={key} selectable style={[styles.h3, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(4), isUser, key)}
              </Text>,
            );
            i++;
            continue;
          }

          if (trimmed.startsWith("## ") || trimmed.startsWith("# ")) {
            const offset = trimmed.startsWith("## ") ? 3 : 2;
            blocks.push(
              <Text key={key} selectable style={[styles.h2, isUser && styles.bodyUser]}>
                {renderInlineSpans(trimmed.slice(offset), isUser, key)}
              </Text>,
            );
            i++;
            continue;
          }

          if (/^[-*]\s+/.test(trimmed)) {
            blocks.push(
              <View key={key} style={styles.bulletRow}>
                <Text style={[styles.bulletDot, isUser && styles.bodyUser]}>•</Text>
                <Text selectable style={[styles.body, styles.flex1, isUser && styles.bodyUser]}>
                  {renderInlineSpans(trimmed.replace(/^[-*]\s+/, ""), isUser, key)}
                </Text>
              </View>,
            );
            i++;
            continue;
          }

          const numMatch = /^(\d+\.)\s+(.*)$/.exec(trimmed);
          if (numMatch) {
            blocks.push(
              <View key={key} style={styles.bulletRow}>
                <Text style={[styles.bulletDot, isUser && styles.bodyUser]}>{numMatch[1]}</Text>
                <Text selectable style={[styles.body, styles.flex1, isUser && styles.bodyUser]}>
                  {renderInlineSpans(numMatch[2], isUser, key)}
                </Text>
              </View>,
            );
            i++;
            continue;
          }

          blocks.push(
            <Text key={key} selectable style={[styles.body, isUser && styles.bodyUser]}>
              {renderInlineSpans(line, isUser, key)}
            </Text>,
          );
          i++;
        }

        return blocks;
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { gap: 3 },
  flex1: { flex: 1 },
  body: { fontSize: 14, lineHeight: 21, color: COLORS.text },
  bodyUser: { color: COLORS.white },
  bold: { fontWeight: "700" },
  italic: { fontStyle: "italic" },
  link: {
    color: COLORS.primary,
    textDecorationLine: "underline",
    fontWeight: "600",
  },
  linkUser: { color: COLORS.white },
  h2: { fontSize: 16, fontWeight: "800", color: COLORS.text, marginTop: 4 },
  h3: { fontSize: 15, fontWeight: "700", color: COLORS.text, marginTop: 3 },
  hr: { height: 1, backgroundColor: COLORS.border, marginVertical: 6 },
  inlineCode: {
    fontFamily: "monospace",
    backgroundColor: COLORS.surfaceMuted,
    color: COLORS.primaryDark,
    fontSize: 13,
  },
  inlineCodeUser: {
    backgroundColor: "rgba(255,255,255,0.2)",
    color: COLORS.white,
  },
  codeBlock: {
    backgroundColor: "#1f1914",
    borderRadius: 10,
    padding: 10,
    marginVertical: 4,
    gap: 6,
  },
  codeHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    borderBottomWidth: 1,
    borderBottomColor: "rgba(255,255,255,0.12)",
    paddingBottom: 4,
  },
  codeLang: {
    fontSize: 10,
    fontWeight: "700",
    color: "#d5ccc0",
    textTransform: "uppercase",
  },
  codeCopyBtn: { flexDirection: "row", alignItems: "center", gap: 4 },
  codeCopyText: { fontSize: 10, fontWeight: "700", color: "#fde6d8" },
  codeText: {
    fontFamily: "monospace",
    fontSize: 12,
    lineHeight: 18,
    color: "#fbfaf7",
  },
  mathBlock: {
    backgroundColor: COLORS.surfaceMuted,
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 8,
    marginVertical: 4,
    alignItems: "center",
  },
  mathBlockText: {
    fontSize: 14,
    fontWeight: "600",
    color: COLORS.text,
    textAlign: "center",
  },
  calloutCard: {
    borderLeftWidth: 3,
    borderRadius: 10,
    paddingHorizontal: 10,
    paddingVertical: 8,
    marginVertical: 4,
    gap: 4,
  },
  calloutTitle: { fontSize: 11, fontWeight: "800", textTransform: "uppercase" },
  quoteBox: {
    borderLeftWidth: 3,
    borderLeftColor: COLORS.primary,
    paddingLeft: 10,
    marginVertical: 2,
  },
  bulletRow: { flexDirection: "row", gap: 6, paddingLeft: 4 },
  bulletDot: { fontSize: 14, fontWeight: "700", color: COLORS.primary },
  tableScroll: { marginVertical: 4 },
  tableWrap: {
    borderWidth: 1,
    borderColor: COLORS.border,
    borderRadius: 8,
    overflow: "hidden",
  },
  tableRow: {
    flexDirection: "row",
    borderBottomWidth: 1,
    borderBottomColor: COLORS.border,
  },
  tableHeaderRow: { backgroundColor: COLORS.surfaceMuted },
  tableCell: {
    minWidth: 96,
    maxWidth: 180,
    paddingHorizontal: 8,
    paddingVertical: 6,
    fontSize: 12,
    lineHeight: 17,
    color: COLORS.text,
  },
  tableHeaderText: { fontWeight: "700", color: COLORS.text },
});
